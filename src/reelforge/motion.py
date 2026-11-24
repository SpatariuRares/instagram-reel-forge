"""The motion of a reel, measured on the frames: the still stretches, the beats and the thresholds
under which the reel is slow. `render` stops if one fails; a reel review reads the same measures
with `reelforge motion`.

On grey frames at 10 per second and 108×192, a pixel changes if its brightness moves by more than
10% from the frame before. A stretch is still when for at least 1 s less than 0.05% of the pixels
change (less than a word lighting up); a beat is a frame in which more than 1% changes (an
entrance, a sticker, a cut). The mean brightness is not enough: a sticker popping out moves it
less than 1%, as if it were still.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

FPS = 10
WIDTH, HEIGHT = 108, 192
PIXEL = 25  # out of 255
STILL = 0.0005
BEAT = 0.01
STILL_MIN = 1.0
# The thresholds: in the first 3 s no still over 1 s, then none over 1.5 s except the closing
# (2 s, Instagram starts over), at most a quarter of the reel still, a beat at least every 3 s.
OPENING, OPENING_STILL = 3.0, 1.0
MAX_STILL, END_STILL = 1.5, 2.0
MAX_FROZEN = 0.25
MAX_QUIET = 3.0


@dataclass
class Motion:
    duration: float
    stills: list[tuple[float, float]]
    beats: list[float]
    quiet: float  # the longest stretch without beats, from the end of a run to the next start

    @property
    def frozen(self) -> float:
        return sum(end - begin for begin, end in self.stills)


def measure(changed: list[float], duration: float) -> Motion:
    """The measures from the share of pixels changed in each frame against the previous one."""
    stills, start = [], None
    for n, share in enumerate([*changed, 1.0]):
        if share < STILL:
            start = n if start is None else start
            continue
        if start is not None and (n - start) / FPS >= STILL_MIN:
            stills.append((start / FPS, min(n / FPS, duration)))
        start = None
    beats = [n / FPS for n, share in enumerate(changed) if share > BEAT and changed[n - 1] <= BEAT]
    quiet = longest = 0
    for share in changed[1:]:
        quiet = 0 if share > BEAT else quiet + 1
        longest = max(longest, quiet)
    return Motion(duration, stills, beats, longest / FPS)


def motion(reel: Path) -> Motion:
    duration = float(
        subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", reel],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    gray = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            reel,
            "-vf",
            f"fps={FPS},scale={WIDTH}:{HEIGHT},format=gray",
        ]
        + ["-f", "rawvideo", "-"],
        capture_output=True,
        check=True,
    ).stdout
    size = WIDTH * HEIGHT
    frames = [gray[i : i + size] for i in range(0, len(gray) - size + 1, size)]
    changed = [0.0] + [
        sum(abs(a - b) > PIXEL for a, b in zip(before, after, strict=True)) / size
        for before, after in zip(frames, frames[1:], strict=False)
    ]
    return measure(changed, duration)


def problems(measured: Motion) -> list[str]:
    """The thresholds the reel fails, one line each."""
    found = []
    for begin, end in measured.stills:
        length = end - begin
        if begin < OPENING and length > OPENING_STILL:
            found.append(f"still from {begin:.1f} s for {length:.1f} s in the first {OPENING:g} s")
        elif end >= measured.duration - 1 / FPS:
            if length > END_STILL:
                found.append(f"closing still for {length:.1f} s, at most {END_STILL:g}")
        elif length > MAX_STILL:
            found.append(f"still from {begin:.1f} s for {length:.1f} s, at most {MAX_STILL:g}")
    if measured.frozen > MAX_FROZEN * measured.duration:
        share = measured.frozen / measured.duration
        found.append(f"still for {share:.0%} of the reel, at most {MAX_FROZEN:.0%}")
    if measured.quiet > MAX_QUIET:
        found.append(f"{measured.quiet:.1f} s without a beat, at most {MAX_QUIET:g}")
    return found


def report(measured: Motion) -> str:
    """The measures to read, for a review."""
    lines = [f"duration: {measured.duration:.1f}s"]
    lines += [f"still: from {begin:.1f}s for {end - begin:.1f}s" for begin, end in measured.stills]
    longest = max((end - begin for begin, end in measured.stills), default=0)
    lines.append(
        f"still in all: {measured.frozen:.1f}s of {measured.duration:.1f}s "
        f"({measured.frozen / measured.duration:.0%}), the longest stretch {longest:.1f}s"
    )
    lines.append("beats at: " + " ".join(f"{t:.1f}" for t in measured.beats) + " s")
    lines.append(f"the longest stretch without beats: {measured.quiet:.1f}s")
    lines += [f"fails: {problem}" for problem in problems(measured)] or ["thresholds: pass"]
    return "\n".join(lines)
