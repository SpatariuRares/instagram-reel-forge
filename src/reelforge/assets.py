"""Quello che un progetto HyperFrames copia in assets/: token, font, suoni e musica del brand pack
(brand.toml), e la grafica della copertina del brand pack, se ne ha una. La presentatrice e le
illustrazioni le copia la resa (render.prepare), le foto il blocco foto."""

import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

from . import brand
from .paths import ASSETS

FONT_STACK = re.compile(r"\s*--font-(display|body):")
# Font, reset e marchio, uguali in tutti i formati; le pile dei font vengono dal brand pack.
BASE_CSS = ASSETS / "base.css"
FONT_STACKS = "/* pile dei font */\n"
# Oltre, a 100 px l'aggancio della copertina va su quattro righe: scende a 88 px.
HOOK_CHARS = 58


def sync(project: Path, post: dict, cf: str, content: Path) -> None:
    """Token, font, suoni e la copertina del post `cf` nel progetto: la grafica di sfondo
    (assets/art.svg) e le sue misure (assets/cover.css) le scrive il brand pack (`cover.art` di
    brand.toml, brand.py); senza, la copertina ha solo la misura dell'aggancio."""
    base(project)
    art = brand.current().art
    if art:
        art(project, post, cf, content)
    else:
        size = hook_size(post["hook_text"])
        (project / "assets/cover.css").write_text(f":root {{\n  --hook-size: {size}px;\n}}\n")


def hook_size(hook: str) -> int:
    """La misura dell'aggancio della copertina, in px: più piccola per gli agganci lunghi."""
    return 100 if len(hook) <= HOOK_CHARS else 88


def base(project: Path) -> None:
    """Quello che ogni progetto copia, di un post o promozionale: token e font del brand pack, reset
    e marchio, i suoni."""
    pack = brand.current()
    fonts = project / "assets/fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    # Le pile dei font dei token possono avere riserve di sistema (Arial Narrow) che il renderer
    # non ha: base.css ha le sue, coi soli file caricati.
    tokens = [line for line in pack.tokens.read_text().splitlines() if not FONT_STACK.match(line)]
    (project / "assets/tokens.css").write_text("\n".join(tokens) + "\n")
    (project / "assets/base.css").write_text(
        BASE_CSS.read_text().replace(FONT_STACKS, pack.font_stacks, 1)
    )
    for font in pack.fonts:
        shutil.copy(font.file, fonts / font.file.name)
    shutil.copytree(pack.sfx, project / "assets/sfx", dirs_exist_ok=True)


def music(project: Path, cf: str, seconds: int) -> None:
    """Il brano del reel, a rotazione tra quelli della musica del brand pack lunghi almeno quanto
    il reel: sempre lo stesso per una startup. Senza musica nel brand pack, il reel resta muto."""
    folder = brand.current().music
    found = sorted(folder.glob("*.mp3")) if folder else []
    tracks = [track for track in found if track_seconds(track) >= seconds]
    target = project / "assets/music.mp3"
    if tracks:
        shutil.copy(tracks[zlib.crc32(cf.encode()) % len(tracks)], target)
        return
    print(f"{cf}: nessun brano in {folder or 'brand.toml'}, il reel resta muto", file=sys.stderr)
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            str(seconds),
            str(target),
        ],
        check=True,
    )


def track_seconds(track: Path) -> float:
    found = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", track],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(found.stdout)
