"""The reader test of a carousel, before the render: agents write text variants of one post, a
fresh ideal reader agent reads each one once per profile, and the engine keeps the data: it checks
the variants, writes what each reader sees, records the readings, scores and ranks them, zips the
finalists and puts the one the author picks in the post. The settings live in reader_settings.py.

Everything lives in <renders>/<post>/variants/, never in the post until the pick:

    01/copy.json        a variant, written by the agents (01, 02, … : two digits or more)
    01/reader.json      what a reader sees: the visible text, written by `variants check`
    01/<profile>.md     the whole request to a fresh reader of that profile
    readings/01.<profile>.<key>.json  one recorded reading; the key is the hash of the text read,
                        the profile and its grid, so a changed variant, profile or grid needs a
                        new reading and the old one stays with the old text
    readings/01.<profile>.<key>.r2.json  the second reading of the same text, when the profile
                        asks `readings = 2` or more (.r3, …)
    readings/01.<profile>.<key>.o1.json  an opinion: one more reader, shown, never counted
    ranking.json        the last ranking; finalists.zip the finalists alone
    choice.json         the picked variant, the text it was read with and its revision (the hash
                        of that text), and the decision: who, when, whether below the threshold
                        and why, the scores, the thresholds and the finalists of that moment
    choices/01.json     the earlier choices, oldest first: a new pick or an unpick moves the
                        current one here, nothing is lost

The commands: `variants check` (the effective settings, the variants that cannot be read and why,
the readings still missing), `variants record` (one reading, checked, or with `--opinion` one
that never counts), `variants rank` (the finalists by the readings combined as the profile's
`aggregate` says, or the recurring doubts when there are none), `variants pick` (the chosen
variant into the post's copy.json: a finalist, or with `--below "<reason>"` a variant every reader
read that stays at or under the threshold) and `variants unpick` (the choice undone, the text
kept). Once a variant is picked, `check` and `render` stop when the visible text of the post is
not the one read. A choice.json without `version`, written before the decision existed, guards
the same.

The readers are simulated: their scores are neither feedback from real people nor a forecast of
saves on Instagram, and every message that shows them says so.
"""

import difflib
import hashlib
import json
import re
import shutil
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from . import config as config_module
from . import series as series_module
from .models import model_of
from .paths import post_folder
from .reader_settings import Profile, Settings, SettingsError, brief_table, effective, number

FOLDER = "variants"
READINGS = "readings"
CHOICE = "choice.json"
CHOICES = "choices"
# The format of choice.json written by pick: 2 has the revision and the decision; a file without
# `version` is the first format (variant, read, hidden), still guarded.
CHOICE_VERSION = 2
VARIANT = re.compile(r"\d{2,}")
# The fields of copy.json a reader sees on top of the slides, when a model has them.
TOP_VISIBLE = ("tag_hook", "hook", "setup", "offer", "proof", "cta")
# The lists of slides a reader sees, by model: the slides, or the news of a recap.
SLIDE_LISTS = ("slides", "news")
SIMULATED = (
    "Simulated readers: not feedback from real people, nor a forecast of saves on Instagram."
)
FIXED_TIME = (2026, 1, 1, 0, 0, 0)

PROMPTS = {
    "it": """{profile}

---

Sei il lettore descritto nel profilo. Stai scorrendo Instagram. Leggi una volta il carosello in
ordine: la slide 1 è la copertina con il gancio, poi le slide nell'ordine della lista.
In prima persona, cosa racconteresti a un collega? Cosa hai capito e cosa stai deducendo? In quale
slide ti fermi o perdi il filo, e perché? Se ci sono numeri, che cosa confrontano? Cosa proveresti
domani? Rispondi solo in base al testo. Se manca un'informazione, dillo. Non riscrivere il
carosello.

Dopo il racconto valuta ogni voce di {grid} usando solo i valori di {scale}. Indica il dubbio più
importante e la slide a cui si riferisce.

Rispondi solo con questo JSON, nell'ordine: prima il racconto, poi i voti.
{answer}

Il carosello:
{carousel}
""",
    "en": """{profile}

---

You are the reader described in the profile. You are scrolling Instagram. Read the carousel once,
in order: slide 1 is the cover with the hook, then the slides in the order of the list.
In the first person, what would you tell a colleague? What did you understand and what are you
inferring? On which slide do you stop or lose the thread, and why? If there are numbers, what do
they compare? What would you try tomorrow? Answer only from the text. If some information is
missing, say so. Do not rewrite the carousel.

After the story, score each item of {grid} using only the values of {scale}. Name the most
important doubt and the slide it refers to.

Answer only with this JSON, in this order: the story first, then the scores.
{answer}

The carousel:
{carousel}
""",
}


class ReaderTestError(Exception):
    """A reader test that cannot go on, in one message."""


@dataclass
class Variant:
    id: str
    folder: Path
    reader: dict | None = None
    problems: list[str] = field(default_factory=list)
    duplicate_of: str | None = None

    @property
    def usable(self) -> bool:
        return self.reader is not None and not self.problems and self.duplicate_of is None


@dataclass
class Status:
    settings: Settings
    variants: list[Variant]
    # The usable variants without every reading of the current text, per profile.
    missing: list[tuple[str, str]]
    # How many readings each of them still needs.
    needed: dict[tuple[str, str], int] = field(default_factory=dict)


def variants_folder(cf: str, out: Path) -> Path:
    return out / cf / FOLDER


def settings_of(cf: str, out: Path) -> Settings:
    """The effective settings of the reader test of `cf`: the project's, with its brief's."""
    config = config_module.project()
    if config.reader_test is None:
        raise ReaderTestError(
            "the project has no reader test: add [reader_test] to reelforge.toml "
            "(reelforge/reader_settings.py has an example)"
        )
    brief = out / cf / "brief.md"
    try:
        table = brief_table(brief)
        return effective(
            config.reader_test, table, config.root, config.language, brief if table else None
        )
    except SettingsError as error:
        raise ReaderTestError(str(error)) from error


def reader_view(copy: dict, hidden: tuple[str, ...]) -> dict:
    """What a reader sees of `copy`: the visible texts of the cover, then every slide in order
    with its visible fields (texts, numbers, units, labels, bubbles), never the caption, the
    sources, the images, the layout or the fields in `hidden`."""
    view = {key: copy[key] for key in TOP_VISIBLE if copy.get(key)}
    for key in SLIDE_LISTS:
        if isinstance(copy.get(key), list):
            view["slides"] = [
                {name: value for name, value in slide.items() if name not in hidden}
                for slide in copy[key]
                if isinstance(slide, dict)
            ]
            break
    return view


def canonical(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def reading_key(reader: dict, profile: Profile, language: str) -> str:
    """The key of a reading: the text read, the profile and its grid. Another key, another
    reading; the threshold and the comparison never change what a reader says."""
    data = {
        "read": reader,
        "profile": profile.text,
        "criteria": profile.criteria,
        "scale": profile.scale.as_dict(),
        "language": language,
    }
    return hashlib.sha256(canonical(data).encode()).hexdigest()[:16]


def prompt(reader: dict, profile: Profile, language: str) -> str:
    """The whole request to a fresh reader: the profile, the reading instructions and the JSON
    of the carousel, nothing else."""
    answer = {
        "story": "...",
        "scores": {criterion: profile.scale.values()[0] for criterion in profile.criteria},
        "doubt": "...",
        "doubt_slide": 1,
    }
    scale = ", ".join(str(value) for value in profile.scale.values())
    return PROMPTS.get(language, PROMPTS["en"]).format(
        profile=profile.text,
        grid=", ".join(profile.criteria),
        scale=scale,
        answer=json.dumps(answer, ensure_ascii=False, indent=2),
        carousel=json.dumps(reader, ensure_ascii=False, indent=2),
    )


def status(cf: str, content: Path, out: Path) -> Status:
    """`variants check`: every variant checked by the rules of its model and against exact
    duplicates, what its reader sees and the request to each reader written, and the readings
    still missing."""
    settings = settings_of(cf, out)
    saved = post_folder(cf, content)
    if not saved.is_dir():
        raise ReaderTestError(f"{cf} has no folder in {content}: write its facts first")
    folder = variants_folder(cf, out)
    found = (
        sorted(
            (path for path in folder.iterdir() if path.is_dir() and VARIANT.fullmatch(path.name)),
            key=lambda path: (len(path.name), path.name),
        )
        if folder.is_dir()
        else []
    )
    variants = [_checked(Variant(path.name, path), cf, saved, settings) for path in found]
    seen: dict[str, str] = {}
    for variant in variants:
        if variant.reader is None or variant.problems:
            continue
        text = canonical(variant.reader)
        if text in seen:
            variant.duplicate_of = seen[text]
        else:
            seen[text] = variant.id
    missing = []
    needed = {}
    for variant in variants:
        target = variant.folder / "reader.json"
        if not variant.usable:
            target.unlink(missing_ok=True)
            for profile in settings.profiles:
                (variant.folder / f"{profile.name}.md").unlink(missing_ok=True)
            continue
        target.write_text(json.dumps(variant.reader, ensure_ascii=False, indent=2) + "\n")
        for profile in settings.profiles:
            request = prompt(variant.reader, profile, settings.language)
            (variant.folder / f"{profile.name}.md").write_text(request)
            have = len(_readings(folder, variant, profile, settings))
            if have < profile.readings:
                missing.append((variant.id, profile.name))
                needed[(variant.id, profile.name)] = profile.readings - have
    return Status(settings, variants, missing, needed)


def _checked(variant: Variant, cf: str, saved: Path, settings: Settings) -> Variant:
    """The variant with its reader's view, or with the problems that keep it from being read:
    copy.json missing or not JSON, or the rules of its model (Model.compose)."""
    file = variant.folder / "copy.json"
    if not file.is_file():
        variant.problems.append("copy.json is missing")
        return variant
    try:
        copy = json.loads(file.read_text())
    except json.JSONDecodeError as error:
        variant.problems.append(f"copy.json is not JSON ({error})")
        return variant
    if not isinstance(copy, dict):
        variant.problems.append("copy.json is not a JSON object")
        return variant
    try:
        series_module.of(copy)
        model_of(copy).compose(cf, saved, copy)
    except series_module.SeriesError as error:
        variant.problems.append(str(error))
        return variant
    except SystemExit as stop:
        variant.problems.append(str(stop.code))
        return variant
    except (KeyError, TypeError, ValueError) as error:
        variant.problems.append(f"copy.json does not compose ({error})")
        return variant
    variant.reader = reader_view(copy, settings.hidden)
    if not variant.reader.get("slides"):
        variant.problems.append("copy.json has no slides for a reader")
    return variant


def _reading_path(folder: Path, variant: str, profile: str, key: str, n: int = 1) -> Path:
    """The file of the reading number `n` of a text: the first one without a number, as before
    several readings existed, then .r2, .r3, …"""
    suffix = "" if n == 1 else f".r{n}"
    return folder / READINGS / f"{variant}.{profile}.{key}{suffix}.json"


def _opinion_path(folder: Path, variant: str, profile: str, key: str, n: int) -> Path:
    return folder / READINGS / f"{variant}.{profile}.{key}.o{n}.json"


def _readings(folder: Path, variant: Variant, profile: Profile, settings: Settings) -> list[dict]:
    """The readings of the current text of `variant` by `profile`, in the order they were
    recorded: the first, then .r2, .r3, … up to the first one missing."""
    key = reading_key(variant.reader, profile, settings.language)
    found = []
    while (path := _reading_path(folder, variant.id, profile.name, key, len(found) + 1)).is_file():
        found.append(json.loads(path.read_text()))
    return found


def _opinions(folder: Path, variant: Variant, profile: Profile, settings: Settings) -> list[dict]:
    """The opinions on the current text of `variant` by `profile`: shown, never counted."""
    key = reading_key(variant.reader, profile, settings.language)
    found = []
    while (path := _opinion_path(folder, variant.id, profile.name, key, len(found) + 1)).is_file():
        found.append(json.loads(path.read_text()))
    return found


def check_report(state: Status, cf: str) -> str:
    """What `variants check` prints: the effective settings, each variant and what is missing."""
    lines = [f"reader test of {cf}: " + state.settings.describe()[0]]
    lines += ["  " + line for line in state.settings.describe()[1:]]
    written = len(state.variants)
    if written != state.settings.variants:
        lines.append(f"{written} variants written of the {state.settings.variants} asked")
    for variant in state.variants:
        if variant.problems:
            problems = "\n    ".join("\n".join(variant.problems).splitlines())
            lines.append(f"variant {variant.id}: not read, it does not work:\n    {problems}")
        elif variant.duplicate_of:
            lines.append(
                f"variant {variant.id}: not read, same visible text as {variant.duplicate_of}"
            )
        else:
            todo = [
                _todo(state, variant.id, profile)
                for profile in state.settings.profiles
                if (variant.id, profile.name) in state.missing
            ]
            lines.append(
                f"variant {variant.id}: "
                + (f"to read by {', '.join(todo)}" if todo else "read by every profile")
            )
    if not any(variant.usable for variant in state.variants):
        lines.append("no variant a reader can read yet")
    elif state.missing:
        lines.append(f"readings missing: {sum(state.needed.values())}, one fresh reader each")
    else:
        lines.append("every reading is there: reelforge variants rank " + cf)
    return "\n".join(lines)


def _todo(state: Status, variant: str, profile: Profile) -> str:
    """A profile still to read a variant, with how many readings it lacks when it asks more
    than one."""
    if profile.readings == 1:
        return profile.name
    missing = state.needed[(variant, profile.name)]
    return f"{profile.name} ({missing} of {profile.readings} readings missing)"


def check_json(state: Status, cf: str, out: Path) -> dict:
    folder = variants_folder(cf, out)
    return {
        "post": cf,
        "settings": {
            "variants": state.settings.variants,
            "language": state.settings.language,
            "brief": str(state.settings.brief) if state.settings.brief else None,
            "profiles": [
                {
                    "name": profile.name,
                    "file": str(profile.file),
                    "criteria": list(profile.criteria),
                    "scale": profile.scale.as_dict(),
                    "threshold": profile.threshold,
                    "compare": profile.compare,
                    "readings": profile.readings,
                    "aggregate": profile.aggregate,
                }
                for profile in state.settings.profiles
            ],
        },
        "variants": [
            {
                "id": variant.id,
                "copy": str(variant.folder / "copy.json"),
                "usable": variant.usable,
                "problems": variant.problems,
                "duplicate_of": variant.duplicate_of,
            }
            for variant in state.variants
        ],
        "to_read": [
            {
                "variant": vid,
                "profile": profile,
                "prompt": str(folder / vid / f"{profile}.md"),
                "missing": state.needed[(vid, profile)],
            }
            for vid, profile in state.missing
        ],
    }


def record(
    cf: str,
    variant_id: str,
    profile_name: str,
    answer: str,
    content: Path,
    out: Path,
    *,
    opinion: bool = False,
) -> Path:
    """`variants record`: one reader's answer for a variant and a profile, checked (the story,
    one score per criterion of the grid on the scale, the main doubt and its slide), kept under
    the key of the text read as its next reading. Once the profile has every reading it asks, a
    new answer is kept only as an `opinion`: shown by the ranking, never in the score, so a
    better score never comes from reading again. Returns the path of the reading."""
    state = status(cf, content, out)
    variant = _variant(state, variant_id)
    profile = next((p for p in state.settings.profiles if p.name == profile_name), None)
    if profile is None:
        names = ", ".join(p.name for p in state.settings.profiles)
        raise ReaderTestError(f"the profile «{profile_name}» does not read {cf}: they are {names}")
    if not variant.usable:
        raise ReaderTestError(f"variant {variant.id} cannot be read: {check_report(state, cf)}")
    reading = _answer(answer, profile, len(variant.reader["slides"]) + 1)
    key = reading_key(variant.reader, profile, state.settings.language)
    folder = variants_folder(cf, out)
    if opinion:
        n = len(_opinions(folder, variant, profile, state.settings)) + 1
        path = _opinion_path(folder, variant.id, profile.name, key, n)
    else:
        n = len(_readings(folder, variant, profile, state.settings)) + 1
        if n > profile.readings:
            asked = f"{profile.readings} reading" + ("s" if profile.readings > 1 else "")
            raise ReaderTestError(
                f"variant {variant.id} already has the {asked} {profile.name} asks: a reading "
                f"is never replaced. To keep this reader's view without counting it, record it "
                f"with --opinion"
            )
        path = _reading_path(folder, variant.id, profile.name, key, n)
    path.parent.mkdir(parents=True, exist_ok=True)
    kept = {
        "variant": variant.id,
        "profile": profile.name,
        "key": key,
        ("opinion" if opinion else "reading"): n,
        **reading,
        "score": profile.score(reading["scores"]),
        "criteria": list(profile.criteria),
        "scale": profile.scale.as_dict(),
        "language": state.settings.language,
        "read": variant.reader,
    }
    path.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n")
    return path


def _answer(answer: str, profile: Profile, slides: int) -> dict:
    """The reading in a reader's `answer`, a JSON object (in a ```json fence too), or the reason
    it does not hold: a failed reading leaves the test incomplete, never a guessed score."""
    text = answer.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fenced:
        text = fenced[1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ReaderTestError(
            f"the answer is not JSON ({error}): the reading is not kept"
        ) from None
    if not isinstance(data, dict):
        raise ReaderTestError("the answer is not a JSON object: the reading is not kept")
    problems = []
    for name in ("story", "doubt"):
        if not isinstance(data.get(name), str) or not data[name].strip():
            problems.append(f"«{name}» is missing")
    scores = data.get("scores")
    if not isinstance(scores, dict):
        problems.append("«scores» is missing")
        scores = {}
    for criterion in profile.criteria:
        if criterion not in scores:
            problems.append(f"the score of «{criterion}» is missing")
        elif not profile.scale.holds(scores[criterion]):
            problems.append(
                f"the score of «{criterion}» is {scores[criterion]}, outside {profile.scale}"
            )
    if extra := sorted(set(scores) - set(profile.criteria)):
        problems.append(f"«{extra[0]}» is not a criterion of the grid")
    slide = data.get("doubt_slide")
    if isinstance(slide, bool) or not isinstance(slide, int) or not 1 <= slide <= slides:
        problems.append(f"«doubt_slide» is a slide from 1 to {slides}")
    if problems:
        raise ReaderTestError("the reading does not hold, it is not kept: " + "; ".join(problems))
    return {
        "story": data["story"].strip(),
        "scores": {criterion: number(scores[criterion]) for criterion in profile.criteria},
        "doubt": data["doubt"].strip(),
        "doubt_slide": slide,
    }


def _variant(state: Status, given: str) -> Variant:
    """The variant named `given`: «04», «4» or «la 04» all name 04."""
    digits = re.sub(r"\D", "", given)
    for variant in state.variants:
        if digits and int(variant.id) == int(digits):
            return variant
    ids = ", ".join(variant.id for variant in state.variants) or "none"
    raise ReaderTestError(f"there is no variant «{given}»: they are {ids}")


@dataclass
class Ranked:
    variant: Variant
    # The readings of each profile, in the order recorded.
    readings: dict[str, list[dict]]
    # The score of each profile: its readings combined as its `aggregate` says.
    scores: dict[str, float]
    # The share of its maximum each score is: profiles with other grids compare on it.
    shares: dict[str, float]
    # The opinions of each profile: shown, never in the scores.
    opinions: dict[str, list[dict]] = field(default_factory=dict)

    @property
    def score(self) -> float:
        """The score the ranking follows: with one profile its score; with more, the lowest
        share of the maximum, so a reader on a smaller grid does not always weigh most."""
        if len(self.scores) == 1:
            return next(iter(self.scores.values()))
        return number(min(self.shares.values()))


def rank(cf: str, content: Path, out: Path) -> tuple[Status, list[Ranked], list[Ranked]]:
    """`variants rank`: every usable variant with its readings and scores, then the finalists,
    those strictly above the threshold of every profile, by their lowest score (with several
    profiles, the lowest share of each profile's maximum), then by id.
    Stops while a reading is missing: an incomplete test ranks nothing."""
    state = status(cf, content, out)
    if state.missing:
        todo = ", ".join(f"{vid} by {profile}" for vid, profile in state.missing)
        raise ReaderTestError(
            f"the reader test of {cf} is incomplete, readings missing: {todo}. Run only those "
            f"readers, record them (reelforge variants record), then rank again"
        )
    usable = [variant for variant in state.variants if variant.usable]
    if not usable:
        raise ReaderTestError(f"{cf} has no variant a reader can read: reelforge variants check")
    folder = variants_folder(cf, out)
    ranked = []
    for variant in usable:
        readings = {
            profile.name: _readings(folder, variant, profile, state.settings)[: profile.readings]
            for profile in state.settings.profiles
        }
        opinions = {
            profile.name: _opinions(folder, variant, profile, state.settings)
            for profile in state.settings.profiles
        }
        scores = {
            profile.name: profile.combined(
                [profile.score(reading["scores"]) for reading in readings[profile.name]]
            )
            for profile in state.settings.profiles
        }
        shares = {
            profile.name: scores[profile.name] / profile.maximum()
            for profile in state.settings.profiles
        }
        ranked.append(Ranked(variant, readings, scores, shares, opinions))
    finalists = [
        entry
        for entry in ranked
        if all(profile.passes(entry.scores[profile.name]) for profile in state.settings.profiles)
    ]
    finalists.sort(key=lambda entry: (-entry.score, int(entry.variant.id)))
    _write_ranking(folder, state, ranked, finalists)
    return state, ranked, finalists


def _write_ranking(folder: Path, state: Status, ranked: list[Ranked], finalists: list[Ranked]):
    data = {
        "simulated": SIMULATED,
        "profiles": [profile.describe() for profile in state.settings.profiles],
        "finalists": [entry.variant.id for entry in finalists],
        "variants": [
            {
                "id": entry.variant.id,
                "scores": entry.scores,
                "score": entry.score,
                "readings": {name: len(found) for name, found in entry.readings.items()},
                "opinions": {name: len(found) for name, found in entry.opinions.items()},
            }
            for entry in ranked
        ],
    }
    (folder / "ranking.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    archive = folder / "finalists.zip"
    archive.unlink(missing_ok=True)
    if not finalists:
        return
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipped:
        for entry in finalists:
            vid = entry.variant.id
            _add(zipped, f"{vid}/copy.json", (entry.variant.folder / "copy.json").read_bytes())
            for profile, found in entry.readings.items():
                for n, reading in enumerate(found, start=1):
                    text = json.dumps(reading, ensure_ascii=False, indent=2) + "\n"
                    name = f"reading-{profile}" + (f"-{n}" if n > 1 else "")
                    _add(zipped, f"{vid}/{name}.json", text.encode())
            for profile, found in entry.opinions.items():
                for n, reading in enumerate(found, start=1):
                    text = json.dumps(reading, ensure_ascii=False, indent=2) + "\n"
                    _add(zipped, f"{vid}/opinion-{profile}-{n}.json", text.encode())


def _add(zipped: zipfile.ZipFile, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, FIXED_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    zipped.writestr(info, data)


def rank_report(cf: str, out: Path, state: Status, ranked: list, finalists: list) -> str:
    """What `variants rank` prints: the finalists with hook, score, what each reader understood,
    the main doubt and the full JSON; without finalists, the recurring problems."""
    folder = variants_folder(cf, out)
    lines = []
    for profile in state.settings.profiles:
        lines.append(f"profile {profile.describe()}")
    if not finalists:
        lines.insert(
            0,
            f"{cf}: no variant above the threshold of every profile, of {len(ranked)} read. "
            "Stop before the render; the threshold stays.",
        )
        lines += recurring(state, ranked)
        lines += _opinion_lines(state, ranked)
        lines.append(SIMULATED)
        return "\n".join(lines)
    lines.insert(0, f"{cf}: {len(finalists)} finalists of {len(ranked)} read, best first")
    for entry in finalists:
        scores = ", ".join(f"{name} {score}" for name, score in entry.scores.items())
        hook = entry.variant.reader.get("hook", "")
        shown = number(entry.score) if len(entry.scores) == 1 else f"lowest {entry.score:.0%}"
        lines.append(f"\n{entry.variant.id}  {shown}  ({scores})  «{hook}»")
        for name, found in entry.readings.items():
            for n, reading in enumerate(found, start=1):
                who = name if len(found) == 1 else f"{name} reading {n} ({reading['score']})"
                lines.append(f"  {who} understood: {reading['story']}")
                lines.append(f"  {who} doubt (slide {reading['doubt_slide']}): {reading['doubt']}")
        lines += _opinion_lines(state, [entry])
        lines.append(f"  {entry.variant.folder / 'copy.json'}")
    lines.append(f"\nfinalists: {folder / 'finalists.zip'}")
    lines.append(f"pick one, even the only one: reelforge variants pick {cf} <id>")
    lines.append(SIMULATED)
    return "\n".join(lines)


def _opinion_lines(state: Status, ranked: list[Ranked]) -> list[str]:
    """The opinions on the variants in `ranked`: their score and what they understood, never
    counted."""
    lines = []
    for entry in ranked:
        for name, found in entry.opinions.items():
            for opinion in found:
                lines.append(
                    f"  {entry.variant.id} {name} opinion, not counted: {opinion['score']}: "
                    f"{opinion['story']} (doubt, slide {opinion['doubt_slide']}: "
                    f"{opinion['doubt']})"
                )
    return lines


def recurring(state: Status, ranked: list[Ranked]) -> list[str]:
    """The recurring problems of the variants read: per profile the mean of each criterion,
    lowest first, and the slides the doubts fall on most."""
    lines = ["recurring problems:"]
    for profile in state.settings.profiles:
        every = [reading for entry in ranked for reading in entry.readings[profile.name]]
        means = {
            criterion: number(sum(reading["scores"][criterion] for reading in every) / len(every))
            for criterion in profile.criteria
        }
        weakest = sorted(means.items(), key=lambda item: (item[1], item[0]))
        lines.append(
            f"  {profile.name}, mean per criterion: "
            + ", ".join(f"{criterion} {mean}" for criterion, mean in weakest)
        )
        slides = Counter(reading["doubt_slide"] for reading in every)
        doubts = defaultdict(list)
        for entry in ranked:
            for reading in entry.readings[profile.name]:
                doubts[reading["doubt_slide"]].append(f"{entry.variant.id}: {reading['doubt']}")
        for slide, count in sorted(slides.items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"  {profile.name}, slide {slide}, {count} doubts:")
            lines += [f"    {doubt}" for doubt in doubts[slide]]
    return lines


def rank_json(cf: str, out: Path, state: Status, ranked: list, finalists: list) -> dict:
    folder = variants_folder(cf, out)

    def reading_json(reading: dict) -> dict:
        return {
            "story": reading["story"],
            "doubt": reading["doubt"],
            "doubt_slide": reading["doubt_slide"],
            "scores": reading["scores"],
            "score": reading["score"],
        }

    def entry_json(entry: Ranked) -> dict:
        return {
            "id": entry.variant.id,
            "hook": entry.variant.reader.get("hook", ""),
            "score": entry.score,
            "scores": entry.scores,
            # The first reading of each profile, as before several readings existed.
            "readings": {name: reading_json(found[0]) for name, found in entry.readings.items()},
            "every_reading": {
                name: [reading_json(reading) for reading in found]
                for name, found in entry.readings.items()
            },
            "opinions": {
                name: [reading_json(opinion) for opinion in found]
                for name, found in entry.opinions.items()
            },
            "copy": str(entry.variant.folder / "copy.json"),
        }

    return {
        "post": cf,
        "simulated": SIMULATED,
        "finalists": [entry_json(entry) for entry in finalists],
        "zip": str(folder / "finalists.zip") if finalists else None,
        "recurring": [] if finalists else recurring(state, ranked)[1:],
    }


def revision(read: dict) -> str:
    """The revision of a text read: the hash of what its reader saw."""
    return hashlib.sha256(canonical(read).encode()).hexdigest()[:16]


def pick(
    cf: str,
    given: str,
    content: Path,
    out: Path,
    *,
    prune: bool = False,
    below: str | None = None,
    by: str | None = None,
) -> str:
    """`variants pick`: the variant the author chose (`given`, «04» or «la 04») into the post's
    copy.json among the drafts, with the text it was read with, its revision and the decision in
    choice.json. A finalist is picked as it is; a variant every reader read that is not a
    finalist only with `below`, the author's reason, kept in the decision. An earlier choice
    moves to choices/. Never over an approved or published post; a copy.json already there is
    kept in variants/replaced/. With `prune`, the other variants, their readings, the ranking and
    the zip go: nothing else."""
    state, ranked, finalists = rank(cf, content, out)
    chosen = _variant(state, given)
    entry = next((item for item in ranked if item.variant.id == chosen.id), None)
    if entry is None:
        raise ReaderTestError(f"variant {chosen.id} cannot be read: {check_report(state, cf)}")
    finalist_ids = [item.variant.id for item in finalists]
    is_finalist = chosen.id in finalist_ids
    if below is not None and not below.strip():
        raise ReaderTestError("--below needs the reason the author picks it under the threshold")
    if is_finalist and below is not None:
        raise ReaderTestError(f"variant {chosen.id} is a finalist: pick it without --below")
    if not is_finalist and below is None:
        ids = ", ".join(finalist_ids) or "none"
        raise ReaderTestError(
            f"variant {chosen.id} is not a finalist: the finalists are {ids}. To choose it "
            f'anyway, give the reason: reelforge variants pick {cf} {chosen.id} --below "<reason>"'
        )
    saved = _not_approved(cf, content, "picking a text never overwrites it")
    folder = variants_folder(cf, out)
    target = saved / "copy.json"
    text = (chosen.folder / "copy.json").read_text()
    text, series_note = _with_series(target, text)
    if target.is_file() and target.read_text() != text:
        replaced = folder / "replaced"
        replaced.mkdir(exist_ok=True)
        count = len(list(replaced.glob("*.json"))) + 1
        shutil.copyfile(target, replaced / f"{count:02d}.json")
    target.write_text(text)
    _to_history(folder)
    choice = {
        "version": CHOICE_VERSION,
        "variant": chosen.id,
        "read": chosen.reader,
        "hidden": list(state.settings.hidden),
        "revision": revision(chosen.reader),
        "decision": {
            "at": _now(),
            "by": by,
            "below_threshold": not is_finalist,
            "reason": below.strip() if below is not None else None,
            "score": entry.score,
            "scores": entry.scores,
            "thresholds": {profile.name: profile.threshold for profile in state.settings.profiles},
            "readings": {name: len(found) for name, found in entry.readings.items()},
            "aggregates": {profile.name: profile.aggregate for profile in state.settings.profiles},
            "finalists": finalist_ids,
            "simulated": SIMULATED,
        },
    }
    (folder / CHOICE).write_text(json.dumps(choice, ensure_ascii=False, indent=2) + "\n")
    if prune:
        for variant in state.variants:
            if variant.id != chosen.id:
                shutil.rmtree(variant.folder)
        for reading in (folder / READINGS).glob("*.json"):
            if reading.name.split(".")[0] != chosen.id:
                reading.unlink()
        for archive in ("finalists.zip", "ranking.json"):
            (folder / archive).unlink(missing_ok=True)
    how = f", below the threshold: {below.strip()}" if below is not None else ""
    how += f"; {series_note}" if series_note else ""
    return f"{cf}: variant {chosen.id} is the text of the post ({target}){how}"


def _with_series(target: Path, text: str) -> tuple[str, str | None]:
    """The text of the picked variant with the series the post keeps (series.kept): the draft's
    in `target`, or the variant's when the draft has none or is not a JSON object; the variant's
    text as it is when that is already its series, and the note when the two differ. A draft with
    a wrong series stops, so a label set badly is fixed by hand, never lost."""
    try:
        draft_copy = json.loads(target.read_text()) if target.is_file() else None
    except json.JSONDecodeError:
        draft_copy = None
    try:
        draft = series_module.of(draft_copy) if isinstance(draft_copy, dict) else None
    except series_module.SeriesError as error:
        raise ReaderTestError(f"{target}: {error}; fix it, then pick again") from None
    copy = json.loads(text)
    named, note = series_module.kept(draft, series_module.of(copy))
    if named == copy.get(series_module.FIELD):
        return text, note
    copy[series_module.FIELD] = named
    return json.dumps(copy, ensure_ascii=False, indent=2) + "\n", note


def unpick(cf: str, content: Path, out: Path) -> str:
    """`variants unpick`: the choice undone, moved to choices/ with when; the post's copy.json
    stays as it is, and `check` and `render` no longer compare it with a variant."""
    folder = variants_folder(cf, out)
    current = folder / CHOICE
    if not current.is_file():
        raise ReaderTestError(f"no variant of {cf} is picked: nothing to undo")
    _not_approved(cf, content, "its choice stays")
    choice = json.loads(current.read_text())
    choice["undone"] = _now()
    current.write_text(json.dumps(choice, ensure_ascii=False, indent=2) + "\n")
    kept = _to_history(folder)
    return (
        f"{cf}: the choice of variant {choice.get('variant')} is undone ({kept}); copy.json "
        "stays as it is"
    )


def _not_approved(cf: str, content: Path, why: str) -> Path:
    """The folder of the post, or a stop when it is already approved or published."""
    saved = post_folder(cf, content)
    config = config_module.project()
    if saved.parent.name in (config.approved, config.published) and saved.parent.parent == content:
        raise ReaderTestError(f"{cf} is already {saved.parent.name}: {why}")
    return saved


def _to_history(folder: Path) -> Path | None:
    """Moves the current choice.json, if any, to choices/NN.json, the next number."""
    current = folder / CHOICE
    if not current.is_file():
        return None
    history = folder / CHOICES
    history.mkdir(exist_ok=True)
    numbers = [int(path.stem) for path in history.glob("*.json") if path.stem.isdigit()]
    target = history / f"{max(numbers, default=0) + 1:02d}.json"
    current.replace(target)
    return target


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def guard(cf: str, content: Path, out: Path) -> None:
    """Once a variant is picked, the visible text of the post must be the one the readers read:
    an image changed is fine, a hook or a slide changed stops with the difference, to be read
    again as a new variant before the render. A choice.json whose revision is not the text it
    records stops too. Without choice.json, nothing; one without `version` guards the same."""
    choice_file = variants_folder(cf, out) / CHOICE
    if not choice_file.is_file():
        return
    choice = json.loads(choice_file.read_text())
    if "revision" in choice and choice["revision"] != revision(choice["read"]):
        raise ReaderTestError(
            f"{choice_file}: choice.json of {cf} does not hold, its revision is not the text it "
            "records (edited by hand?): pick the variant again (reelforge variants pick)"
        )
    copy = json.loads((post_folder(cf, content) / "copy.json").read_text())
    now = reader_view(copy, tuple(choice["hidden"]))
    if canonical(now) == canonical(choice["read"]):
        return
    before = json.dumps(choice["read"], ensure_ascii=False, indent=2).splitlines()
    after = json.dumps(now, ensure_ascii=False, indent=2).splitlines()
    diff = "\n".join(
        difflib.unified_diff(
            before, after, f"variant {choice['variant']}", "copy.json", lineterm=""
        )
    )
    raise ReaderTestError(
        f"the visible text of {cf} is not the variant {choice['variant']} the readers read:\n"
        f"{diff}\nTo keep it, put it in a new variant (variants/<id>/copy.json), have it read "
        f"(reelforge variants check {cf}) and pick it."
    )
