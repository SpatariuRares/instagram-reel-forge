"""The Voiceover of a post, as the `voice` skill writes it in the voices folder of the post:
voice.wav, the whole spoken audio, and timings.json, where each block of the script starts and
ends. One script block is one scene of the reel: the voiceover sets how long the scenes last and
becomes a track of the reel (compose.reel_plan). A post without the two files has no voiceover
and its reel stays as it was. Next to them, the presenter track (visemes.py, `reelforge
presenter-track`) lip syncs the talking poses; without it the presenter stays still."""

import json
import shutil
import sys
import tomllib
import wave
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path

from . import blinks, brand
from .paths import post_folder

# The voices folder of a post, and the brand pack's settings of the `voice` skill ([knowledge]),
# whose `[files]` may rename the two files.
FOLDER = "voices"
KEY = "speech_voice"
# Where the reel project keeps its copy of voice.wav: with it the reel is voiced (place, voiced).
ASSET = "assets/voice.wav"
# The presenter track, next to voice.wav, and the version of its format render reads.
TRACK = "presenter-track.json"
TRACK_VERSION = 1
VISEMES = ("rest", "closed", "fv", "small", "round", "open", "wide")


@dataclass(frozen=True)
class FileNames:
    """The names of the two files of a voiceover in the voices folder: those of the `voice` skill
    (skills/voice/scripts/speech_settings.py) unless the settings rename them."""

    wav: str = "voice.wav"
    timings: str = "timings.json"


@dataclass(frozen=True)
class Track:
    """The presenter track (visemes.py): one viseme per frame of the mouth, frame i from
    i/mouth_rate - lead seconds, and one level of the talking bob per frame, frame i at
    i/bob_rate seconds."""

    mouth_rate: float
    lead: float
    visemes: tuple[str, ...]
    bob_rate: float
    bob: tuple[float, ...]
    # The blinks (blinks.py): how long one lasts and when each starts, in seconds; none in a
    # track without them.
    blink_duration: float = 0.0
    blinks: tuple[float, ...] = ()
    poses: tuple[tuple[float, str], ...] = ()


@dataclass(frozen=True)
class Voiceover:
    """voice.wav, how long it lasts and where each block of the script starts, in seconds; and
    the presenter track, if the step wrote it."""

    wav: Path
    seconds: float
    starts: tuple[float, ...]
    track: Track | None = None

    def scene_ends(self) -> tuple[float, ...]:
        """Where each voiced scene of the reel ends, on its time grid (hundredths of a second):
        where the next script block starts, the last one where the voiceover ends."""
        return tuple(round(end, 2) for end in (*self.starts[1:], self.seconds))


def file_names() -> FileNames:
    """The names of the two files: those `[files]` of the speech_voice settings of the brand pack
    declares, the skill's for the others and without the settings. `[files]` gives the voice
    without its extension: `voice` for voice.wav."""
    default = FileNames()
    settings = brand.current().knowledge.get(KEY)
    if settings is None or not settings.is_file():
        return default
    try:
        files = tomllib.loads(settings.read_text()).get("files", {})
    except tomllib.TOMLDecodeError as error:
        sys.exit(f"{settings}: not TOML ({error})")
    voice = files.get("voice")
    return FileNames(
        wav=default.wav if voice is None else f"{voice}.wav",
        timings=files.get("timings", default.timings),
    )


def found(cf: str, content: Path, scenes: int) -> Voiceover | None:
    """The voiceover of the post `cf`, in the voices folder of its post folder, for a reel of
    `scenes` scenes; None without one. Stops if only one of the two files is there or if the
    script has more blocks than the reel scenes."""
    folder = post_folder(cf, content) / FOLDER
    names = file_names()
    wav, timings = folder / names.wav, folder / names.timings
    if not wav.is_file() and not timings.is_file():
        return None
    for present, missing in ((wav, timings), (timings, wav)):
        if not missing.is_file():
            sys.exit(f"{cf}: {present} without {missing.name}, the voiceover needs both")
    seconds = length(wav)
    starts = starts_of(timings, seconds)
    if len(starts) > scenes:
        sys.exit(
            f"{cf}: the voiceover has {len(starts)} blocks and the reel {scenes} scenes:"
            " one script block per scene"
        )
    return Voiceover(wav, seconds, starts, track_of(cf, folder / TRACK, wav, timings))


def track_of(cf: str, file: Path, wav: Path, timings: Path) -> Track | None:
    """The presenter track next to voice.wav; None without it. Stops if it is older than
    voice.wav or timings.json (the audio or its timings, whose words place the pose changes, were
    redone after it) or if it is not a track of this version."""
    if not file.is_file():
        return None
    for source in (wav, timings):
        if file.stat().st_mtime < source.stat().st_mtime:
            sys.exit(
                f"{cf}: {file} is older than {source.name}: run `reelforge presenter-track {cf}`"
                " again"
            )
    try:
        data = json.loads(file.read_text())
        if data["version"] != TRACK_VERSION:
            raise ValueError(f"version {data['version']!r}, not {TRACK_VERSION}")
        mouth, bob = data["mouth"], data["bob"]
        track = Track(
            float(mouth["rate"]),
            float(mouth["lead"]),
            tuple(mouth["visemes"]),
            float(bob["rate"]),
            tuple(float(level) for level in bob["envelope"]),
        )
        track = with_blinks(track, data)
        track = replace(track, poses=poses_of(data.get("poses", [])))
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(
            f"{cf}: {file} is not a presenter track ({error}): run `reelforge presenter-track {cf}`"
        )
    unknown = sorted(set(track.visemes) - set(VISEMES))
    if unknown or track.mouth_rate <= 0 or track.bob_rate <= 0:
        sys.exit(f"{cf}: {file} is not a presenter track: run `reelforge presenter-track {cf}`")
    return track


def with_blinks(track: Track, data: dict) -> Track:
    """The track with the blinks of its `blink` key, if it has one (blinks.read)."""
    duration, times = blinks.read(data.get(blinks.KEY))
    return replace(track, blink_duration=duration, blinks=times)


def word_starts(timings: Path) -> tuple[float, ...]:
    """Where each word of the script starts, in seconds of voice.wav, from the optional `words`
    of the blocks of timings.json ([{"word", "start", "end"}, …], as the `voice` skill writes
    them when its Transcription Provider times words); none without them. Stops if a block has
    `words` that are not a list of words with their start in seconds."""
    blocks = json.loads(timings.read_text())
    starts = []
    for n, block in enumerate(blocks, start=1):
        words = block.get("words", []) if isinstance(block, dict) else []
        for word in words if isinstance(words, list) else [None]:
            start = word.get("start") if isinstance(word, dict) else None
            if not isinstance(start, int | float) or isinstance(start, bool):
                sys.exit(f"{timings}: block {n} has a word without a start in seconds")
            starts.append(float(start))
    return tuple(sorted(starts))


def poses_of(poses: list) -> tuple[tuple[float, str], ...]:
    """The pose track of a presenter track (pose_track.py): each change as (time in the reel,
    pose), in time order; raises ValueError or TypeError if it is not one."""
    changes = tuple((round(float(at), 2), str(pose)) for at, pose in poses)
    if any(type(pose) is not str for _, pose in poses):
        raise ValueError("a pose change without the name of its pose")
    if any(b[0] < a[0] for a, b in pairwise(changes)):
        raise ValueError("pose changes not in time order")
    return changes


def place(project: Path, voiceover: Voiceover | None) -> None:
    """The copy of voice.wav in the reel project; without a voiceover, not even the copy of a
    previous fill, which would make the render take the reel as voiced."""
    (project / ASSET).unlink(missing_ok=True)
    if voiceover:
        shutil.copy(voiceover.wav, project / ASSET)


def voiced(project: Path) -> bool:
    """Whether the reel project has its copy of a voiceover (place)."""
    return (project / ASSET).is_file()


def length(wav: Path) -> float:
    """How long voice.wav lasts, in seconds; stops if it is not a WAV."""
    try:
        with wave.open(str(wav)) as audio:
            return audio.getnframes() / audio.getframerate()
    except (wave.Error, EOFError) as error:
        sys.exit(f"{wav}: not a WAV ({error})")


def starts_of(timings: Path, seconds: float) -> tuple[float, ...]:
    """Where each block of the script starts, from timings.json. Stops if it is not a JSON list
    of blocks with their `start` in seconds, or if a scene would last nothing: each block must
    start after the one before it and the last one before the voiceover ends (`seconds`), on the
    time grid of the reel (hundredths of a second)."""
    try:
        blocks = json.loads(timings.read_text())
    except ValueError as error:
        sys.exit(f"{timings}: not JSON ({error})")
    if not isinstance(blocks, list):
        sys.exit(f"{timings}: not a list of blocks")
    if not blocks:
        sys.exit(f"{timings}: no block")
    starts = []
    for n, block in enumerate(blocks, start=1):
        start = block.get("start") if isinstance(block, dict) else None
        if not isinstance(start, int | float) or isinstance(start, bool):
            sys.exit(f"{timings}: block {n} without a start in seconds")
        if starts and round(start, 2) <= round(starts[-1], 2):
            sys.exit(f"{timings}: block {n} starts at {start:g}, not after block {n - 1}")
        starts.append(float(start))
    if round(starts[-1], 2) >= round(seconds, 2):
        sys.exit(
            f"{timings}: block {len(starts)} starts at {starts[-1]:g}, not before the end of the"
            f" voiceover ({seconds:g} seconds)"
        )
    return tuple(starts)
