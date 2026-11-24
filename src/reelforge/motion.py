"""Il movimento di un reel, misurato sui fotogrammi: i tratti fermi, i colpi e le soglie sotto cui
il reel è lento (la critica dei reel, .claude/skills/auxio-critica). `render` si ferma se una non
passa; la critica legge le stesse misure con `reelforge motion`.

Sui fotogrammi in grigio a 10 al secondo e 108×192, un pixel cambia se la sua luminosità si sposta
di oltre il 10% dal fotogramma prima. Un tratto è fermo quando per almeno 1 s cambia meno dello
0,05% dei pixel (meno di una parola che si accende); un colpo è un fotogramma in cui cambia oltre
l'1% (un ingresso, un adesivo, un taglio). La media della luminosità non basta: un adesivo che salta
fuori la sposta meno dell'1%, come se fosse fermo.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

FPS = 10
WIDTH, HEIGHT = 108, 192
PIXEL = 25  # su 255
STILL = 0.0005
BEAT = 0.01
STILL_MIN = 1.0
# Le soglie: nei primi 3 s nessun fermo oltre 1 s, poi nessuno oltre 1,5 s tranne la chiusura (2 s,
# Instagram riparte da capo), al più un quarto del reel fermo, un colpo almeno ogni 3 s.
OPENING, OPENING_STILL = 3.0, 1.0
MAX_STILL, END_STILL = 1.5, 2.0
MAX_FROZEN = 0.25
MAX_QUIET = 3.0


@dataclass
class Motion:
    duration: float
    stills: list[tuple[float, float]]
    beats: list[float]
    quiet: float  # il tratto più lungo senza colpi, dalla fine di una serie all'inizio della dopo

    @property
    def frozen(self) -> float:
        return sum(end - begin for begin, end in self.stills)


def measure(changed: list[float], duration: float) -> Motion:
    """Le misure dalla quota di pixel cambiati in ogni fotogramma rispetto al precedente."""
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
    """Le soglie che il reel non passa, una riga ciascuna."""
    found = []
    for begin, end in measured.stills:
        length = end - begin
        if begin < OPENING and length > OPENING_STILL:
            found.append(f"fermo da {begin:.1f} s per {length:.1f} s nei primi {OPENING:g} s")
        elif end >= measured.duration - 1 / FPS:
            if length > END_STILL:
                found.append(f"chiusura ferma per {length:.1f} s, al più {END_STILL:g}")
        elif length > MAX_STILL:
            found.append(f"fermo da {begin:.1f} s per {length:.1f} s, al più {MAX_STILL:g}")
    if measured.frozen > MAX_FROZEN * measured.duration:
        share = measured.frozen / measured.duration
        found.append(f"fermo per il {share:.0%} del reel, al più il {MAX_FROZEN:.0%}")
    if measured.quiet > MAX_QUIET:
        found.append(f"{measured.quiet:.1f} s senza un colpo, al più {MAX_QUIET:g}")
    return found


def report(measured: Motion) -> str:
    """Le misure da leggere, per la critica."""
    lines = [f"durata: {measured.duration:.1f}s"]
    lines += [f"fermo: da {begin:.1f}s per {end - begin:.1f}s" for begin, end in measured.stills]
    longest = max((end - begin for begin, end in measured.stills), default=0)
    lines.append(
        f"fermo in tutto: {measured.frozen:.1f}s su {measured.duration:.1f}s "
        f"({measured.frozen / measured.duration:.0%}), il tratto più lungo {longest:.1f}s"
    )
    lines.append("colpi a: " + " ".join(f"{t:.1f}" for t in measured.beats) + " s")
    lines.append(f"il tratto più lungo senza colpi: {measured.quiet:.1f}s")
    lines += [f"non passa: {problem}" for problem in problems(measured)] or ["soglie: passano"]
    return "\n".join(lines)
