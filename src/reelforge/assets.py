"""Quello che un progetto HyperFrames copia in assets/: token e font del sito (i social non hanno
colori propri), sagome, copertina, suoni e la musica del reel. La presentatrice e le illustrazioni
le copia la resa (render.prepare), le foto il blocco foto."""

import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

from .cover import cover_css
from .geo import ITALY, REGIONS
from .paths import ASSETS, FRONTEND, slug

TOKENS = FRONTEND / "src/design-system/tokens.css"
FONTSOURCE = FRONTEND / "node_modules/@fontsource-variable"
FONTS = [
    FONTSOURCE / "mona-sans/files/mona-sans-latin-wdth-normal.woff2",
    FONTSOURCE / "wix-madefor-display/files/wix-madefor-display-latin-wght-normal.woff2",
]
FONT_STACK = re.compile(r"\s*--font-(display|body):")
# Font, reset e marchio, uguali in tutti i formati.
BASE_CSS = ASSETS / "base.css"
SFX = ASSETS / "audio/sfx"
MUSIC = ASSETS / "audio/music"


def sync(
    project: Path, region: str | None, points: list[list[float]], hook: str, variant: int = 0
) -> None:
    """Token, font, sagome, la copertina del post (cover.css) e i suoni nel progetto."""
    base(project)
    # Senza regione (la presentazione, le spiegazioni) la copertina mostra l'Italia intera.
    shape = REGIONS / f"{slug(region)}.svg" if region else ITALY
    shutil.copy(shape, project / "assets/region.svg")
    (project / "assets/cover.css").write_text(
        cover_css(shape, region, points if region else [], hook, variant)
    )


def base(project: Path) -> None:
    """Quello che ogni progetto copia, di un post o promozionale: token e font del sito, reset e
    marchio, la sagoma dell'Italia, i suoni."""
    fonts = project / "assets/fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    # Le pile dei font del sito hanno riserve di sistema (Arial Narrow) che il renderer non ha:
    # le pagine dei formati dichiarano le loro, coi soli file caricati.
    tokens = [line for line in TOKENS.read_text().splitlines() if not FONT_STACK.match(line)]
    (project / "assets/tokens.css").write_text("\n".join(tokens) + "\n")
    shutil.copy(BASE_CSS, project / "assets/base.css")
    for font in FONTS:
        shutil.copy(font, fonts / font.name)
    shutil.copy(ITALY, project / "assets/italy.svg")
    shutil.copytree(SFX, project / "assets/sfx", dirs_exist_ok=True)


def music(project: Path, cf: str, seconds: int) -> None:
    """Il brano del reel, a rotazione tra quelli in assets/audio/music/ lunghi almeno quanto il
    reel: sempre lo stesso per una startup."""
    tracks = [track for track in sorted(MUSIC.glob("*.mp3")) if track_seconds(track) >= seconds]
    target = project / "assets/music.mp3"
    if tracks:
        shutil.copy(tracks[zlib.crc32(cf.encode()) % len(tracks)], target)
        return
    print(f"{cf}: nessun brano in {MUSIC}, il reel resta muto", file=sys.stderr)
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
