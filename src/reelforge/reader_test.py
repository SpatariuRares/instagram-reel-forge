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
    ranking.json        the last ranking; finalists.zip the finalists alone
    choice.json         the picked variant and the text it was read with

The commands: `variants check` (the effective settings, the variants that cannot be read and why,
the readings still missing), `variants record` (one reading, checked), `variants rank` (the
finalists, or the recurring doubts when there are none) and `variants pick` (the chosen variant
into the post's copy.json). Once a variant is picked, `check` and `render` stop when the visible
text of the post is not the one read.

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
from pathlib import Path

from . import config as config_module
from .models import model_of
from .paths import post_folder
from .reader_settings import Profile, Settings, SettingsError, brief_table, effective, number

FOLDER = "variants"
READINGS = "readings"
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
    # The usable variants without a current reading, per profile.
    missing: list[tuple[str, str]]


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
            if _reading(folder, variant, profile, settings) is None:
                missing.append((variant.id, profile.name))
    return Status(settings, variants, missing)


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
        model_of(copy).compose(cf, saved, copy)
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


def _reading_path(folder: Path, variant: str, profile: str, key: str) -> Path:
    return folder / READINGS / f"{variant}.{profile}.{key}.json"


def _reading(folder: Path, variant: Variant, profile: Profile, settings: Settings) -> dict | None:
    key = reading_key(variant.reader, profile, settings.language)
    path = _reading_path(folder, variant.id, profile.name, key)
    return json.loads(path.read_text()) if path.is_file() else None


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
            todo = [profile for vid, profile in state.missing if vid == variant.id]
            lines.append(
                f"variant {variant.id}: "
                + (f"to read by {', '.join(todo)}" if todo else "read by every profile")
            )
    if not any(variant.usable for variant in state.variants):
        lines.append("no variant a reader can read yet")
    elif state.missing:
        lines.append(f"readings missing: {len(state.missing)}, one fresh reader each")
    else:
        lines.append("every reading is there: reelforge variants rank " + cf)
    return "\n".join(lines)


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
            }
            for vid, profile in state.missing
        ],
    }


def record(
    cf: str, variant_id: str, profile_name: str, answer: str, content: Path, out: Path
) -> Path:
    """`variants record`: one reader's answer for a variant and a profile, checked (the story,
    one score per criterion of the grid on the scale, the main doubt and its slide), kept under
    the key of the text read. Returns the path of the reading."""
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
    path = _reading_path(variants_folder(cf, out), variant.id, profile.name, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    kept = {
        "variant": variant.id,
        "profile": profile.name,
        "key": key,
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
    readings: dict[str, dict]
    # The score of each profile.
    scores: dict[str, float]
    # The share of its maximum each score is: profiles with other grids compare on it.
    shares: dict[str, float]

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
            profile.name: _reading(folder, variant, profile, state.settings)
            for profile in state.settings.profiles
        }
        scores = {
            profile.name: profile.score(readings[profile.name]["scores"])
            for profile in state.settings.profiles
        }
        shares = {
            profile.name: scores[profile.name] / profile.maximum()
            for profile in state.settings.profiles
        }
        ranked.append(Ranked(variant, readings, scores, shares))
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
            {"id": entry.variant.id, "scores": entry.scores, "score": entry.score}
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
            for profile, reading in entry.readings.items():
                text = json.dumps(reading, ensure_ascii=False, indent=2) + "\n"
                _add(zipped, f"{vid}/reading-{profile}.json", text.encode())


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
        lines.append(SIMULATED)
        return "\n".join(lines)
    lines.insert(0, f"{cf}: {len(finalists)} finalists of {len(ranked)} read, best first")
    for entry in finalists:
        scores = ", ".join(f"{name} {score}" for name, score in entry.scores.items())
        hook = entry.variant.reader.get("hook", "")
        shown = number(entry.score) if len(entry.scores) == 1 else f"lowest {entry.score:.0%}"
        lines.append(f"\n{entry.variant.id}  {shown}  ({scores})  «{hook}»")
        for name, reading in entry.readings.items():
            lines.append(f"  {name} understood: {reading['story']}")
            lines.append(f"  {name} doubt (slide {reading['doubt_slide']}): {reading['doubt']}")
        lines.append(f"  {entry.variant.folder / 'copy.json'}")
    lines.append(f"\nfinalists: {folder / 'finalists.zip'}")
    lines.append(f"pick one, even the only one: reelforge variants pick {cf} <id>")
    lines.append(SIMULATED)
    return "\n".join(lines)


def recurring(state: Status, ranked: list[Ranked]) -> list[str]:
    """The recurring problems of the variants read: per profile the mean of each criterion,
    lowest first, and the slides the doubts fall on most."""
    lines = ["recurring problems:"]
    for profile in state.settings.profiles:
        means = {
            criterion: number(
                sum(entry.readings[profile.name]["scores"][criterion] for entry in ranked)
                / len(ranked)
            )
            for criterion in profile.criteria
        }
        weakest = sorted(means.items(), key=lambda item: (item[1], item[0]))
        lines.append(
            f"  {profile.name}, mean per criterion: "
            + ", ".join(f"{criterion} {mean}" for criterion, mean in weakest)
        )
        slides = Counter(entry.readings[profile.name]["doubt_slide"] for entry in ranked)
        doubts = defaultdict(list)
        for entry in ranked:
            reading = entry.readings[profile.name]
            doubts[reading["doubt_slide"]].append(f"{entry.variant.id}: {reading['doubt']}")
        for slide, count in sorted(slides.items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"  {profile.name}, slide {slide}, {count} doubts:")
            lines += [f"    {doubt}" for doubt in doubts[slide]]
    return lines


def rank_json(cf: str, out: Path, state: Status, ranked: list, finalists: list) -> dict:
    folder = variants_folder(cf, out)

    def entry_json(entry: Ranked) -> dict:
        return {
            "id": entry.variant.id,
            "hook": entry.variant.reader.get("hook", ""),
            "score": entry.score,
            "scores": entry.scores,
            "readings": {
                name: {
                    "story": reading["story"],
                    "doubt": reading["doubt"],
                    "doubt_slide": reading["doubt_slide"],
                    "scores": reading["scores"],
                }
                for name, reading in entry.readings.items()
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


def pick(cf: str, given: str, content: Path, out: Path, *, prune: bool = False) -> str:
    """`variants pick`: the finalist the author chose (`given`, «04» or «la 04») into the post's
    copy.json among the drafts, with the text it was read with in choice.json. Never over an
    approved or published post; a copy.json already there is kept in variants/replaced/. With
    `prune`, the other variants, their readings, the ranking and the zip go: nothing else."""
    state, _, finalists = rank(cf, content, out)
    chosen = _variant(state, given)
    if chosen.id not in [entry.variant.id for entry in finalists]:
        ids = ", ".join(entry.variant.id for entry in finalists) or "none"
        raise ReaderTestError(f"variant {chosen.id} is not a finalist: the finalists are {ids}")
    saved = post_folder(cf, content)
    config = config_module.project()
    if saved.parent.name in (config.approved, config.published) and saved.parent.parent == content:
        raise ReaderTestError(
            f"{cf} is already {saved.parent.name}: picking a text never overwrites it"
        )
    folder = variants_folder(cf, out)
    target = saved / "copy.json"
    text = (chosen.folder / "copy.json").read_text()
    if target.is_file() and target.read_text() != text:
        replaced = folder / "replaced"
        replaced.mkdir(exist_ok=True)
        count = len(list(replaced.glob("*.json"))) + 1
        shutil.copyfile(target, replaced / f"{count:02d}.json")
    target.write_text(text)
    choice = {"variant": chosen.id, "read": chosen.reader, "hidden": list(state.settings.hidden)}
    (folder / "choice.json").write_text(json.dumps(choice, ensure_ascii=False, indent=2) + "\n")
    if prune:
        for variant in state.variants:
            if variant.id != chosen.id:
                shutil.rmtree(variant.folder)
        for reading in (folder / READINGS).glob("*.json"):
            if reading.name.split(".")[0] != chosen.id:
                reading.unlink()
        for archive in ("finalists.zip", "ranking.json"):
            (folder / archive).unlink(missing_ok=True)
    return f"{cf}: variant {chosen.id} is the text of the post ({target})"


def guard(cf: str, content: Path, out: Path) -> None:
    """Once a variant is picked, the visible text of the post must be the one the readers read:
    an image changed is fine, a hook or a slide changed stops with the difference, to be read
    again as a new variant before the render. Without choice.json, nothing."""
    choice_file = variants_folder(cf, out) / "choice.json"
    if not choice_file.is_file():
        return
    choice = json.loads(choice_file.read_text())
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
