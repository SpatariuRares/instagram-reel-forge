"""The loudness of a reel after the render: the EBU R128 measure of ffmpeg and the correction
towards the social level. HyperFrames mixes music and effects without bringing them to a level:
the reels came out around -18 LUFS, quieter than the others in the feed."""

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# The social level: Instagram and TikTok sit between -16 and -14 integrated LUFS.
TARGET = -15.0
TOLERANCE = 1.0
# The highest true peak allowed, in dBTP: above it, the AAC encoding of the socials distorts.
PEAK_MAX = -1.0
# The ceiling of the limiter, in amplitude (-3.1 dBFS): under PEAK_MAX even after the AAC
# re-encoding, which raises the peaks by 1-2 dB (with 0.84 a reel came out at +2 dBTP).
LIMIT = 0.70
# Under this correction, in dB, the file stays as it is: one re-encoding less.
MIN_GAIN = 0.3

INTEGRATED = re.compile(r"Integrated loudness:\s+I:\s+(-?[\d.]+|-inf) LUFS")
TRUE_PEAK = re.compile(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf) dBFS")


@dataclass
class Loudness:
    integrated: float  # LUFS
    peak: float  # dBTP


def parse(log: str) -> Loudness:
    """The summary that `ffmpeg -af ebur128=peak=true` writes at the end."""
    integrated, peak = INTEGRATED.search(log), TRUE_PEAK.search(log)
    if not integrated or not peak:
        raise ValueError("no EBU R128 summary: does the file have an audio track?")
    return Loudness(float(integrated[1]), float(peak[1]))


def measure(reel: Path) -> Loudness:
    done = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", reel, "-af", "ebur128=peak=true"]
        + ["-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    try:
        return parse(done.stderr)
    except ValueError as error:
        sys.exit(f"{reel}: {error}")


def gain(measured: Loudness) -> float:
    """How many dB are missing to the social level; 0 if the reel is already close."""
    missing = TARGET - measured.integrated
    return 0.0 if abs(missing) < MIN_GAIN else round(missing, 1)


def normalize(reel: Path) -> Loudness:
    """Brings the reel to the social level, with the limiter on the peaks; the video is copied
    without re-encoding it. Returns the measure after the correction."""
    measured = measure(reel)
    db = gain(measured)
    if not db:
        return measured
    louder = reel.with_name(f"{reel.stem}.loudness{reel.suffix}")
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", reel, "-c:v", "copy"]
        + ["-af", f"volume={db}dB,alimiter=limit={LIMIT}:level=false:attack=1:release=60"]
        + ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", louder],
        check=True,
    )
    louder.replace(reel)
    return measure(reel)


def silent(track: Path) -> bool:
    """A music track with no sound: the stand-in of a brand pack without music (assets.music),
    or no track at all."""
    return not track.is_file() or measure(track).peak == float("-inf")


def problems(measured: Loudness, music: bool = True) -> list[str]:
    """What is off. Without music the reel has only short sound effects: their integrated loudness
    cannot reach the social level under the limiter, so only the peak counts."""
    found = []
    if music and abs(measured.integrated - TARGET) > TOLERANCE:
        found.append(f"audio at {measured.integrated} LUFS, outside {TARGET} ± {TOLERANCE}")
    if measured.peak > PEAK_MAX:
        found.append(f"peak at {measured.peak} dBTP, at most {PEAK_MAX}")
    return found


def report(measured: Loudness) -> str:
    return f"audio: {measured.integrated} LUFS, peak {measured.peak} dBTP"
