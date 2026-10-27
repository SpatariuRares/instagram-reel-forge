"""Quello che un progetto HyperFrames copia in assets/: token e font del sito (i social non hanno
colori propri), sagome, copertina, suoni, la presentatrice e la musica del reel."""

import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

from .content import EXPLAINER_REEL, EXPLAINERS
from .cover import cover_css
from .geo import ITALY, REGIONS
from .paths import ASSETS, FRONTEND, TEMPLATES, slug
from .presenter import BASE_OUTFIT, FIXED_POSES, POSES, dress

TOKENS = FRONTEND / "src/design-system/tokens.css"
FONTSOURCE = FRONTEND / "node_modules/@fontsource-variable"
FONTS = [
    FONTSOURCE / "mona-sans/files/mona-sans-latin-wdth-normal.woff2",
    FONTSOURCE / "wix-madefor-display/files/wix-madefor-display-latin-wght-normal.woff2",
]
FONT_STACK = re.compile(r"\s*--font-(display|body):")
# Font, reset e marchio, uguali in tutti i modelli.
BASE_CSS = ASSETS / "base.css"
SFX = ASSETS / "audio/sfx"
MUSIC = ASSETS / "audio/music"
REEL_SECONDS = 15
# La foto d'esempio del modello: le vere vengono dai Dati comunicati (facts.json, `photos`).
EXAMPLE_PHOTO = ASSETS / "brand/foto-esempio.jpg"
# L'esempio dei modelli: Pedalia, a Carpi.
TEMPLATE_REGION = "EMILIA-ROMAGNA"
TEMPLATE_POINTS = [[10.8853, 44.7839]]


def sync_templates() -> None:
    """Gli asset in tutti i modelli, per l'anteprima."""
    for project in sorted(TEMPLATES.iterdir()):
        # La spiegazione ha l'Italia intera in copertina.
        sync(project, *((None, []) if project.name in EXPLAINERS else ()))
    music(TEMPLATES / "reel", "modello")
    music(TEMPLATES / EXPLAINER_REEL, "modello")


def sync(
    project: Path,
    region: str | None = TEMPLATE_REGION,
    points: list[list[float]] = TEMPLATE_POINTS,
    hook: str = "",
    variant: int = 0,
) -> None:
    fonts = project / "assets/fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    # Le pile dei font del sito hanno riserve di sistema (Arial Narrow) che il renderer non ha:
    # i modelli dichiarano le loro, coi soli file caricati.
    tokens = [line for line in TOKENS.read_text().splitlines() if not FONT_STACK.match(line)]
    (project / "assets/tokens.css").write_text("\n".join(tokens) + "\n")
    shutil.copy(BASE_CSS, project / "assets/base.css")
    for font in FONTS:
        shutil.copy(font, fonts / font.name)
    shutil.copy(ITALY, project / "assets/italy.svg")
    # Senza regione (la presentazione) la copertina mostra l'Italia intera.
    shape = REGIONS / f"{slug(region)}.svg" if region else ITALY
    shutil.copy(shape, project / "assets/region.svg")
    (project / "assets/cover.css").write_text(
        cover_css(shape, region, points if region else [], hook, variant)
    )
    shutil.copytree(SFX, project / "assets/sfx", dirs_exist_ok=True)
    if project.name in EXPLAINERS:
        dress(project, BASE_OUTFIT, FIXED_POSES)
    # Il reel di una startup le usa tutte, una o due per scena.
    if project.name == "reel":
        dress(project, BASE_OUTFIT, POSES)
    if project.name == "post":
        shutil.copy(EXAMPLE_PHOTO, project / "assets/photo-1.jpg")


def music(project: Path, cf: str, seconds: int = REEL_SECONDS) -> None:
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
