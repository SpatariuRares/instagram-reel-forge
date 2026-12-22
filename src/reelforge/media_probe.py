"""The media probe: what the Engine reads from a rendered video or an audio track (its audio
stream, its loudness, its motion) and the loudness correction of a reel. Two adapters: `FFmpeg`
runs ffprobe and ffmpeg through `run`, the only place that calls them (the length of a music track
and the JPEG of a still go through it too); `MemoryProbe` answers from values set in advance, for
tests. The analysis and its thresholds stay in loudness.py and motion.py."""

import math
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from . import loudness, motion
from .loudness import TARGET, Loudness
from .motion import Motion

MISSING = "{} not found: install FFmpeg (ffmpeg and ffprobe) and put it on PATH"


class MediaProbe(Protocol):
    def has_audio(self, media: Path) -> bool:
        """Whether the file has an audio stream."""
        ...

    def loudness(self, media: Path) -> Loudness:
        """The EBU R128 measure of the file."""
        ...

    def normalize(self, reel: Path, target: float = TARGET) -> Loudness:
        """Brings the reel to the social level (`target` LUFS) in place; the measure after the
        correction."""
        ...

    def motion(self, reel: Path) -> Motion:
        """The motion measures of the reel."""
        ...


def run(args: list, text: bool = True) -> subprocess.CompletedProcess:
    """Runs ffprobe or ffmpeg (the first of `args`); stops with one message when it is not on
    PATH."""
    try:
        return subprocess.run(args, capture_output=True, text=text, check=True)
    except FileNotFoundError:
        sys.exit(MISSING.format(args[0]))


def duration(media: Path) -> float:
    """How long the file lasts, in seconds."""
    return float(
        run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", media]
        ).stdout
    )


def jpeg(png: Path, image: Path) -> None:
    """The PNG `png` as the JPEG `image`."""
    run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(png), "-q:v", "2", str(image)])


# An animated slide lasts at least LOOP_MIN seconds, in whole loops of its image, and at most
# LOOP_MAX: a short GIF plays a few times, a long clip is cut.
LOOP_MIN = 6.0
LOOP_MAX = 15.0


def loop_seconds(length: float) -> float:
    """How long the slide of an animated image of `length` seconds lasts: whole loops up to
    LOOP_MIN, never past LOOP_MAX."""
    if length <= 0:
        return LOOP_MIN
    return min(math.ceil(LOOP_MIN / length - 1e-9) * length, LOOP_MAX)


def animation(source: Path, loop: Path, poster: Path) -> float:
    """The animated image `source` (a GIF or an MP4) as `loop`, a silent H.264 MP4 repeated for
    loop_seconds, and its first frame as the PNG `poster`; how long the loop lasts."""
    seconds = loop_seconds(duration(source))
    run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(source), "-frames:v", "1", str(poster)])
    run(
        [
            "ffmpeg", "-loglevel", "error", "-y", "-stream_loop", "-1", "-i", str(source),
            "-t", f"{seconds:.3f}", "-an",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
            "-c:v", "libx264", "-movflags", "+faststart", str(loop),
        ]
    )  # fmt: skip
    return seconds


def video_size(media: Path) -> tuple[int, int] | None:
    """The width and height of the first video stream of `media`; None if it has none or ffprobe
    cannot read it."""
    try:
        found = run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(media),
            ]
        ).stdout.strip()  # fmt: skip
    except subprocess.CalledProcessError:
        return None
    width, _, height = found.partition("x")
    return (int(width), int(height)) if width.isdigit() and height.isdigit() else None


def color_transfer(media: Path) -> str:
    """The transfer characteristic of the first video stream of `media` (`bt709`, `arib-std-b67`
    for HLG, `smpte2084` for PQ); empty when it has none or ffprobe does not say."""
    found = run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=color_transfer", "-of", "csv=p=0", str(media),
        ]
    ).stdout.strip()  # fmt: skip
    return "" if found in ("unknown", "N/A") else found


def has_stream(media: Path, kind: str) -> bool:
    """Whether `media` has a stream of `kind` (`a` audio, `v` video)."""
    done = run(
        ["ffprobe", "-v", "error", "-select_streams", kind, "-show_entries", "stream=index"]
        + ["-of", "csv=p=0", str(media)]
    )
    return bool(done.stdout.strip())


def filters() -> str:
    """The list of the filters of the ffmpeg on PATH, as `ffmpeg -filters` prints it."""
    return run(["ffmpeg", "-hide_banner", "-filters"]).stdout


class FFmpeg:
    """The probe on the ffprobe and ffmpeg binaries on PATH."""

    _run = staticmethod(run)

    def has_audio(self, media: Path) -> bool:
        done = self._run(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index"]
            + ["-of", "csv=p=0", media]
        )
        return bool(done.stdout.strip())

    def loudness(self, media: Path) -> Loudness:
        done = self._run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", media, "-af", "ebur128=peak=true"]
            + ["-f", "null", "-"]
        )
        try:
            return loudness.parse(done.stderr)
        except ValueError as error:
            sys.exit(f"{media}: {error}")

    def normalize(self, reel: Path, target: float = TARGET) -> Loudness:
        """The video is copied without re-encoding it; under the minimum correction the file
        stays as it is."""
        measured = self.loudness(reel)
        db = loudness.gain(measured, target)
        if not db:
            return measured
        louder = reel.with_name(f"{reel.stem}.loudness{reel.suffix}")
        self._run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", reel, "-c:v", "copy"]
            + ["-af", f"volume={db}dB,{loudness.LIMITER}"]
            + ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", louder]
        )
        louder.replace(reel)
        return self.loudness(reel)

    def motion(self, reel: Path) -> Motion:
        seconds = duration(reel)
        scale = f"fps={motion.FPS},scale={motion.WIDTH}:{motion.HEIGHT},format=gray"
        gray = self._run(
            ["ffmpeg", "-v", "error", "-i", reel, "-vf", scale, "-f", "rawvideo", "-"],
            text=False,
        ).stdout
        return motion.measure(motion.changes(gray), seconds)


@dataclass
class MemoryProbe:
    """The probe for tests: an audio stream or not, the loudness of each file (silence when
    unset), the loudness after the correction (the one before when unset) and the motion. It
    keeps the files it measured, the reels it normalized and the target of each correction."""

    audio: bool = True
    levels: dict[Path, Loudness] = field(default_factory=dict)
    corrected: Loudness | None = None
    pace: Motion = field(default_factory=lambda: Motion(1.0, [], [0.0], 0.0))
    measured: list[Path] = field(default_factory=list)
    normalized: list[Path] = field(default_factory=list)
    targets: list[float] = field(default_factory=list)

    def has_audio(self, media: Path) -> bool:
        return self.audio

    def loudness(self, media: Path) -> Loudness:
        self.measured.append(media)
        return self.levels.get(media, Loudness(-70.0, float("-inf")))

    def normalize(self, reel: Path, target: float = TARGET) -> Loudness:
        self.normalized.append(reel)
        self.targets.append(target)
        return self.corrected or self.levels.get(reel, Loudness(-70.0, float("-inf")))

    def motion(self, reel: Path) -> Motion:
        return self.pace


FFMPEG = FFmpeg()
