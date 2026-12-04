"""What the brand pack gives a reel besides its blocks: the music track, as an absolute source
the Renderer stages, and the size of the hook of the cover. The Renderer stages the tokens, fonts,
effects and cover art itself (hyperframes.base)."""

import subprocess
import sys
import zlib
from pathlib import Path

from . import brand

# Beyond this, at 100 px the hook of the cover goes over four lines: it drops to 88 px.
HOOK_CHARS = 58


def hook_size(hook: str) -> int:
    """The size of the hook of the cover, in px: smaller for long hooks."""
    return 100 if len(hook) <= HOOK_CHARS else 88


def music(cf: str, seconds: int) -> Path | None:
    """The track of the reel, as an absolute source, rotating among the brand pack tracks at
    least as long as the reel: always the same one for a post. Without music in the brand pack,
    the reel stays silent. The Renderer stages it in its project."""
    folder = brand.current().music
    found = sorted(folder.glob("*.mp3")) if folder else []
    tracks = [track for track in found if track_seconds(track) >= seconds]
    if tracks:
        return tracks[zlib.crc32(cf.encode()) % len(tracks)].absolute()
    if found:
        print(f"{cf}: no track in {folder}, the reel stays silent", file=sys.stderr)
    return None


def track_seconds(track: Path) -> float:
    found = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", track],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(found.stdout)
