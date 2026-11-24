"""What a HyperFrames project copies into assets/: tokens, fonts, sounds and music of the brand
pack (brand.toml), and the cover art of the brand pack, if it has one. The render copies the
presenter and the illustrations (render.prepare), the photo block the photos."""

import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

from . import brand
from .paths import ASSETS

FONT_STACK = re.compile(r"\s*--font-(display|body):")
# Fonts, reset and brand, the same in all the formats; the font stacks come from the brand pack.
BASE_CSS = ASSETS / "base.css"
FONT_STACKS = "/* font stacks */\n"
# Beyond this, at 100 px the hook of the cover goes over four lines: it drops to 88 px.
HOOK_CHARS = 58
# The art of a brand pack without `cover.art`: the formats mask the cover with assets/art.svg,
# and a missing file is an error of the HyperFrames check.
NO_ART = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"></svg>\n'


def sync(project: Path, post: dict, cf: str, content: Path) -> None:
    """Tokens, fonts, sounds and the cover of the post `cf` in the project: the background art
    (assets/art.svg) and its measures (assets/cover.css) are written by the brand pack
    (`cover.art` of brand.toml, brand.py); without it, the cover only has the size of the hook
    and an empty art, so the mask of the formats finds its file and draws nothing."""
    base(project)
    art = brand.current().art
    if art:
        art(project, post, cf, content)
    else:
        size = hook_size(post["hook_text"])
        (project / "assets/art.svg").write_text(NO_ART)
        (project / "assets/cover.css").write_text(f":root {{\n  --hook-size: {size}px;\n}}\n")


def hook_size(hook: str) -> int:
    """The size of the hook of the cover, in px: smaller for long hooks."""
    return 100 if len(hook) <= HOOK_CHARS else 88


def base(project: Path) -> None:
    """What every project copies, of a post or promotional: tokens and fonts of the brand pack,
    reset and brand, the sounds."""
    pack = brand.current()
    fonts = project / "assets/fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    # The font stacks of the tokens may have system fallbacks (Arial Narrow) the renderer does not
    # have: base.css has its own, with only the loaded files.
    tokens = [line for line in pack.tokens.read_text().splitlines() if not FONT_STACK.match(line)]
    (project / "assets/tokens.css").write_text("\n".join(tokens) + "\n")
    (project / "assets/base.css").write_text(
        BASE_CSS.read_text().replace(FONT_STACKS, pack.font_stacks, 1)
    )
    for font in pack.fonts:
        shutil.copy(font.file, fonts / font.file.name)
    shutil.copytree(pack.sfx, project / "assets/sfx", dirs_exist_ok=True)


def music(project: Path, cf: str, seconds: int) -> None:
    """The track of the reel, rotating among the brand pack tracks at least as long as the reel:
    always the same one for a post. Without music in the brand pack, the reel stays silent."""
    folder = brand.current().music
    found = sorted(folder.glob("*.mp3")) if folder else []
    tracks = [track for track in found if track_seconds(track) >= seconds]
    target = project / "assets/music.mp3"
    if tracks:
        shutil.copy(tracks[zlib.crc32(cf.encode()) % len(tracks)], target)
        return
    print(f"{cf}: no track in {folder or 'brand.toml'}, the reel stays silent", file=sys.stderr)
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
