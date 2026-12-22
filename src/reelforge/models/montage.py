"""The montage model (`"format": "montage"`): a reel cut from the author's own footage, only a
reel. The Engine assembles the footage from cuts.json (montage_media.py, `reelforge montage
assemble`); this model reads its structure and the spoken words of words.json (words.py), and
lays over the footage the opener, the inserts anchored to the words and the captions.

Its fields in copy.json: `footage` (the folder of the clips, relative to the project root, outside
the post folder), `caption`, `cover_at` (seconds of the cut timeline for the cover, 0 without),
`opener` (optional, `{"until": "<word ref>"}`: a voice-message bubble over the camera until that
word) and `inserts` (optional, each `{"at": "<word ref>", "seconds", "image", "kind": "panel" |
"card", "zoom": {"x", "y", "scale"}, "source"}`). A word ref is `"<word>"` or `"<word>#<n>"`
(words.ref). The rules that hold without slides apply to it as to every model: the caption and the
references of facts.json (model.with_slides)."""

import array
import json
import sys
import wave
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from .. import post_formats, voiceover, words
from ..rules import caption_problems, reference_problems
from ..texts import hook_text
from .model import Model, require

FORMAT = "montage"
FIELDS = ("footage", "caption")
# The kinds of insert: `panel` covers the camera full screen, `card` floats over it.
KINDS = ("panel", "card")
# A montage of the author's voice sits a little louder than the other reels.
LOUDNESS = -14.0
# Where `reelforge montage assemble` writes the assembled footage, in the renders of the post.
ASSEMBLED = "montage/footage.mp4"
# The bars of the voice message of the opener.
BARS = 32


def compose(cf: str, saved: Path, copy: dict) -> dict:
    """A montage, from its folder `saved`: copy.json with its fields, cuts.json and words.json
    well formed, the word refs of the opener and of the inserts on words of words.json, the
    images of the inserts in the post folder, the inserts one after the other, their sources
    among the research facts and the caption with the rules of every model. The composed post
    has the start of each insert and the end of the opener, in seconds, and the images."""
    require(cf, copy, FIELDS)
    try:
        formats = post_formats.of(copy)
    except post_formats.FormatsError as error:
        sys.exit(f"copy.json of {cf}: {error}")
    if formats != ("reel",):
        sys.exit(f'copy.json of {cf}: a montage makes only a reel, write "formats": ["reel"]')
    known = saved / "facts.json"
    found = json.loads(known.read_text()) if known.exists() else {}
    research = found.get("research", [])
    problems = cut_problems(saved, copy)
    try:
        spoken = words.load(saved)
    except words.WordsError as error:
        spoken = None
        problems.append(str(error))
    cover_at = copy.get("cover_at", 0)
    if not _seconds(cover_at):
        problems.append("«cover_at» is a number of seconds of the cut timeline")
    opener, opener_problems = _opener(copy.get("opener"), spoken)
    inserts, insert_problems = _inserts(copy.get("inserts", []), spoken, saved, research)
    problems += opener_problems + insert_problems
    problems += caption_problems(copy["caption"], found)
    problems += reference_problems(found, [])
    if problems:
        name = copy.get("name") or cf
        sys.exit(f"the montage {name} does not work:\n" + "\n".join(problems))
    images = list(dict.fromkeys(saved / insert["image"] for insert in inserts))
    return copy | {
        "research": research,
        "hook_text": hook_text(str(copy.get("hook", ""))),
        "cover_at": cover_at,
        "inserts": inserts,
        "images": images,
        **({"opener": opener} if opener else {}),
    }


def cut_problems(saved: Path, copy: dict) -> list[str]:
    """cuts.json missing or malformed, then each cut against the clips of the footage folder of
    copy.json, relative to the project root: the clip there, `in` before `out`, `out` within the
    clip (montage_media.cut_problems)."""
    from .. import config, montage_media

    try:
        cuts = montage_media.load_cuts(saved)
    except montage_media.MontageError as error:
        return [str(error)]
    return montage_media.cut_problems(config.project().root, copy, cuts)


def _seconds(value: object, *, positive: bool = False) -> bool:
    if not isinstance(value, int | float) or isinstance(value, bool):
        return False
    return value > 0 if positive else value >= 0


def _at(where: str, name: object, spoken: list[words.Word] | None) -> tuple[float | None, list]:
    """The start of the word `name` refers to; None and the problem if it refers to none."""
    if spoken is None:
        return None, []
    if not isinstance(name, str):
        return None, [f"{where}: a word ref is a text, «<word>» or «<word>#<n>»"]
    try:
        return words.ref(spoken, name).start, []
    except words.WordsError as error:
        return None, [f"{where}: {error}"]


def _opener(opener: object, spoken: list[words.Word] | None) -> tuple[dict | None, list[str]]:
    """The opener with its end, the start of the word of `until`."""
    if opener is None:
        return None, []
    if not isinstance(opener, dict) or "until" not in opener:
        return None, ['opener: {"until": "<word ref>"}']
    end, problems = _at("opener", opener["until"], spoken)
    if end is not None and end <= 0:
        problems.append("opener: «until» is a word after the start")
    return (opener | {"end": end} if end else None), problems


def _inserts(
    inserts: object, spoken: list[words.Word] | None, saved: Path, research: list
) -> tuple[list[dict], list[str]]:
    """The inserts with their start, and what is wrong in them: the fields, the word ref, the
    image in the post folder, the source among the research facts and the overlaps."""
    if not isinstance(inserts, list):
        return [], ["«inserts» is a list of inserts"]
    urls = {fact.get("url") for fact in research if isinstance(fact, dict)}
    folder = saved.resolve()
    found, problems = [], []
    for n, insert in enumerate(inserts, start=1):
        where = f"insert {n}"
        if not isinstance(insert, dict):
            problems.append(f"{where}: an object with at, seconds, image and kind")
            continue
        start, wrong = _at(where, insert.get("at"), spoken)
        if not _seconds(insert.get("seconds"), positive=True):
            wrong.append(f"{where}: «seconds» is a number of seconds above 0")
        if insert.get("kind") not in KINDS:
            wrong.append(f"{where}: «kind» is {' or '.join(KINDS)}")
        image = insert.get("image")
        path = (saved / image).resolve() if isinstance(image, str) and image else None
        if path is None or not path.is_relative_to(folder) or path == folder:
            wrong.append(f"{where}: «image» is a file of the post folder")
        elif not path.is_file():
            wrong.append(f"{where}: {image} is not in {saved}")
        if "zoom" in insert and not _zoom(insert["zoom"]):
            wrong.append(f"{where}: «zoom» is {{x, y from 0 to 1, scale from 1}}")
        if "source" in insert and insert["source"] not in urls:
            wrong.append(f"{where}: the source {insert['source']} is not a fact url in facts.json")
        problems += wrong
        if not wrong and start is not None:
            found.append((n, insert | {"start": start}))
    found.sort(key=lambda pair: pair[1]["start"])
    for (before, first), (after, second) in zip(found, found[1:], strict=False):
        end = round(first["start"] + first["seconds"], 2)
        if second["start"] < end:
            problems.append(
                f"insert {after} (at «{second['at']}», {second['start']:g} s) starts before "
                f"insert {before} ends ({end:g} s)"
            )
    return [insert for _, insert in found], problems


def _zoom(zoom: object) -> bool:
    if not isinstance(zoom, dict) or set(zoom) - {"x", "y", "scale"}:
        return False
    x, y, scale = zoom.get("x", 0.5), zoom.get("y", 0.5), zoom.get("scale", 1)
    return all(_seconds(v) and v <= 1 for v in (x, y)) and _seconds(scale) and scale >= 1


def reel_plan(cf: str, post: dict, content: Path, out: Path):
    """The reel Scene Plan of a montage: the assembled footage under the whole reel (stops if
    `reelforge montage assemble` has not written it), the cut voice as its Voiceover with the
    timings.json of words.json, the opener and the inserts over the footage and the caption
    groups of the words, all on the cut timeline; the cover at `cover_at`, at -14 LUFS."""
    from .. import compose
    from ..paths import post_folder

    folder = post_folder(cf, content)
    footage = out / cf / ASSEMBLED
    voice = folder / voiceover.FOLDER / voiceover.file_names().wav
    for needed in (footage, voice):
        if not needed.is_file():
            sys.exit(f"{cf}: {needed} is missing: run `reelforge montage assemble {cf}` first")
    try:
        spoken = words.load(folder)
    except words.WordsError as error:
        sys.exit(f"{cf}: {error}")
    write_timings(voice.parent / voiceover.file_names().timings, spoken)
    seconds = round(voiceover.length(voice), 2)
    overlays = []
    if opener := post.get("opener"):
        overlays.append(
            compose.Overlay(
                "opener", 0, opener["end"], {"levels": levels(voice, opener["end"], BARS)}
            )
        )
    for insert in post.get("inserts", []):
        start = insert["start"]
        fields = {"image": Path(insert["image"]).name}
        if "zoom" in insert:
            fields["zoom"] = {"x": 0.5, "y": 0.5, "scale": 1} | insert["zoom"]
        if "source" in insert:
            fields["site"] = (urlsplit(insert["source"]).hostname or "").removeprefix("www.")
        length = round(min(insert["seconds"], seconds - start), 2)
        overlays.append(compose.Overlay(insert["kind"], start, length, fields))
    spoken_sound = replace(compose.VOICEOVER, src=str(voice.absolute()), seconds=seconds)
    return compose.ReelPlan(
        (),
        (),
        None,
        spoken_sound,
        seconds,
        footage=compose.FootageTrack(str(footage.absolute()), seconds),
        overlays=tuple(overlays),
        captions=tuple(words.groups(spoken, seconds)),
        cover=float(post.get("cover_at", 0)),
        loudness=LOUDNESS,
    )


def write_timings(timings: Path, spoken: list[words.Word]) -> None:
    """The timings.json of the Voiceover from words.json, rewritten only when it changes."""
    text = json.dumps(words.timings(spoken), ensure_ascii=False, indent=2) + "\n"
    if not timings.is_file() or timings.read_text() != text:
        timings.write_text(text)


def levels(wav: Path, until: float, bars: int) -> list[float]:
    """How loud the voice is in each of `bars` stretches of its first `until` seconds, from 0.2
    to 1, for the bars of the voice message; flat if the WAV is not 16-bit."""
    with wave.open(str(wav)) as audio:
        if audio.getsampwidth() != 2:
            return [0.6] * bars
        channels, rate = audio.getnchannels(), audio.getframerate()
        samples = array.array("h", audio.readframes(int(until * rate)))
    if sys.byteorder == "big":
        samples.byteswap()
    mono = samples[::channels]
    size = max(1, len(mono) // bars)
    rms = [(sum(v * v for v in mono[n * size : (n + 1) * size]) / size) ** 0.5 for n in range(bars)]
    top = max(rms) or 1
    return [round(0.2 + 0.8 * value / top, 2) for value in rms]


MODEL = Model(
    name=FORMAT,
    carousel=lambda post: [],
    reel=lambda post: [],
    compose=compose,
    loudness=LOUDNESS,
    reel_plan=reel_plan,
    cover=lambda copy: float(at) if _seconds(at := copy.get("cover_at", 0)) else 0.0,
)
