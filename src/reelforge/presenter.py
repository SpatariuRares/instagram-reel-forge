"""The presenter of the explainers, if the brand pack has one ([presenter] in brand.toml): one
folder per outfit, one PNG per pose or expression. Folder, base outfit, names of poses and
expressions come from the brand pack; the blocks ask for a pose by role (`greet`, `celebrate`,
…), and in their fragments the image is `assets/presenter/<role>.png`. A brand pack without a
presenter works: the blocks remove her."""

import json
import re
import shutil
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from .brand import Presenter

# The roles of the cover and closing poses, always those: a point cannot use them.
FIXED_ROLES = ("greet", "celebrate")
# The image of the presenter in the block fragments, by role or by pose.
IMAGE = re.compile(r"assets/presenter/([\w-]+)\.png")
# The elements that show her: a <div> with only the <img> inside, or the <img> alone.
SHOWN = (
    re.compile(r'\n?[ \t]*<div [^>]*><img [^>]*src="assets/presenter/[^"]*"[^>]*></div>'),
    re.compile(r'\n?[ \t]*<img [^>]*src="assets/presenter/[^"]*"[^>]*>'),
)
# The files of an outfit folder that are not poses: the character sheet, the expression sheets
# and the mouth and eyelid sheets, kept to redo the cut-outs (outfit.py, mouths.py, eyelids.py),
# and the fit files of the talking poses. The patches themselves (mouths/<pose>/, eyelids/) are
# copied.
SHEETS = ("foglio.*", "espressioni-*", "mouth-sheet-*", "mouth-fit-*", "eyelid-sheet-*")
# The visemes of the lip sync with a mouth patch, in the order of the mouth sheet after its
# neutral head (mouths.py); `rest` shows the pose's own mouth. The presenter track (visemes.py)
# names one of them, or `rest`, per frame.
VISEMES = ("closed", "small", "open", "wide", "round", "fv")
REST = "rest"


def pose(presenter: Presenter, role: str) -> str:
    """The pose of the role `role`; stops if the brand pack does not give it."""
    if role not in presenter.roles:
        sys.exit(
            f"the brand pack gives no pose for the role «{role}» ([presenter.roles] of brand.toml)"
        )
    return presenter.roles[role]


def fixed_poses(presenter: Presenter) -> tuple[str, ...]:
    """The cover and closing poses."""
    return tuple(presenter.roles[role] for role in FIXED_ROLES if role in presenter.roles)


def staged(source: str, presenter: Presenter | None) -> str:
    """The fragment of a block with the poses in place of the roles; without a presenter, without
    the elements that show her."""
    if presenter is None:
        for shown in SHOWN:
            source = shown.sub("", source)
        return source
    return IMAGE.sub(lambda m: f"assets/presenter/{pose(presenter, m[1])}.png", source)


def dress(project: Path, presenter: Presenter, outfit: str, poses: tuple[str, ...]) -> None:
    """The presenter poses in the outfit of the post, in assets/presenter/: all from the same
    outfit, so it stops if one is missing instead of taking it from another."""
    source = presenter.folder / outfit
    missing = [pose for pose in poses if not (source / f"{pose}.png").exists()]
    if missing:
        sys.exit(f"outfit «{outfit}» without the poses {', '.join(missing)} ({source})")
    target = project / "assets/presenter"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(*SHEETS))


@dataclass(frozen=True)
class Patch:
    """A patch over a pose, a mouth or the closed eyelids: its image in the reel project and its
    box on the pose PNG as it is on disk (not mirrored), in pose pixels."""

    src: str
    x: float
    y: float
    w: float
    h: float


def patch(box: dict) -> Patch:
    """The patch of a box of a fit file ({"file", "x", "y", "w", "h"}, the file in the outfit
    folder). Raises KeyError, TypeError or ValueError on a malformed box."""
    return Patch(
        f"assets/presenter/{box['file']}",
        float(box["x"]),
        float(box["y"]),
        float(box["w"]),
        float(box["h"]),
    )


@dataclass(frozen=True)
class Talking:
    """A talking pose: its size in pixels and its mouth patches, each (viseme, patch), from its
    fit file."""

    pose: str
    width: int
    height: int
    mouths: tuple[tuple[str, Patch], ...]


def outfit_of(post: dict, presenter: Presenter | None) -> str | None:
    """The outfit of the post: its own `outfit`, otherwise the base outfit of the presenter; None
    without either."""
    return post.get("outfit") or (presenter.base_outfit if presenter else None)


def talking(presenter: Presenter, outfit: str, pose: str) -> Talking | None:
    """The talking pose `pose` of the outfit, with its mouths; None if the brand pack does not
    list it among the talking poses of the outfit ([presenter.talking]). Stops on a fit file it
    cannot read."""
    if pose not in presenter.talking.get(outfit, ()):
        return None
    file = presenter.fit_file(outfit, pose)
    try:
        fit = json.loads(file.read_text())
        mouths = tuple((viseme, patch(box)) for viseme, box in fit["mouths"].items())
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"{file}: not a mouth fit file ({error}): cut it again with `reelforge mouths`")
    png = presenter.folder / outfit / f"{pose}.png"
    if not png.exists():
        # The same stop as dress: the Scene Plan reads the pose before the reel is dressed.
        sys.exit(f"outfit «{outfit}» without the poses {pose} ({png.parent})")
    width, height = png_size(png)
    return Talking(pose, width, height, mouths)


def png_size(file: Path) -> tuple[int, int]:
    """The width and height of a PNG, from its header; stops if it is not a PNG."""
    head = file.read_bytes()[:24]
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        sys.exit(f"{file}: not a PNG")
    return struct.unpack(">II", head[16:24])
