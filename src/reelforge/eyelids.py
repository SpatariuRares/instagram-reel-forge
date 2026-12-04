"""One-off: the eyelid patch of one talking pose from its eyelid sheet, for the blinks of the
presenter (blinks.py). Like mouths.py it needs numpy and Pillow (the `outfit` extra), and it
finds the head on the pose the same way.

The eyelid sheet is a 2×1 grid of equal cells on a white background, the same head at the angle
of the pose (not front-facing) and at the same size in both, only the eyes changing:

    neutral   blink

`neutral` is the head as it is drawn on the pose, eyes open; `blink` the same head with the eyes
closed. `eyelids(sheet, outfit, pose)` finds the window where the closed eyes differ from the
neutral head, finds the neutral head on the pose, and writes into the outfit folder:

    eyelids/<pose>.png           # the patch, RGBA, feathered, at the size of the pose
    eyelid-sheet-<pose>.<ext>    # the sheet, kept to redo the cut

and adds the patch to the fit file of the pose (mouth-fit-<pose>.json, next to its mouths, which
it keeps; `reelforge mouths` keeps the eyelids in turn):

    "eyelids": {"file": "eyelids/explain.png", "sheet": "eyelid-sheet-explain.png",
                "scale": 0.5, "match": 0.97, "x": 96, "y": 52, "w": 63, "h": 22}

`x`, `y`, `w`, `h` in pose pixels on the pose PNG as it is on disk (not mirrored), as the mouths.

Derived from blink-fit.py of Talking Explainer (https://github.com/brewed-ops/talking-explainer),
MIT License, Copyright (c) 2026 Kenneth Villar (docs/licenses/talking-explainer.txt): the blink
as a patch of the closed eyes over the pose, found on it by normalized cross-correlation over
scales, feathered at its edge and clamped to the pose. Reimplemented with numpy and Pillow only
(no torch), cutting one patch per pose from its own sheet with the window of mouths.py.
"""

import json
import shutil
import sys
from pathlib import Path

from .mouths import Layout, fitted, previous
from .outfit import required

# The sheet kept in the outfit folder (presenter.SHEETS leaves it out), and the patch.
EYELID_SHEET = "eyelid-sheet-{pose}"
PATCH = "eyelids/{pose}.png"
LAYOUT = Layout(
    ("neutral", "blink"),
    2,
    1,
    "an eyelid sheet is a 2×1 grid of the same head on white, neutral and blink (eyes closed)",
    True,
    "the closed eyes",
)


def eyelids(sheet: Path, outfit: str, pose: str) -> None:
    """The eyelid patch of `pose` in the outfit `outfit` from `sheet`, into its fit file."""
    presenter = required()
    if pose not in presenter.poses:
        sys.exit(f"the brand pack has no pose «{pose}» (presenter.poses of brand.toml)")
    folder = presenter.folder / outfit
    if not (folder / f"{pose}.png").is_file():
        sys.exit(f"outfit «{outfit}» without the pose {pose} ({folder})")
    fit, patches = fitted(sheet, folder / f"{pose}.png", LAYOUT)
    [(patch, box)] = patches
    file = PATCH.format(pose=pose)
    (folder / file).parent.mkdir(parents=True, exist_ok=True)
    patch.save(folder / file)
    kept = folder / f"{EYELID_SHEET.format(pose=pose)}{sheet.suffix}"
    if sheet.resolve() != kept.resolve():
        shutil.copy(sheet, kept)
    target = presenter.fit_file(outfit, pose)
    found = {"pose": pose, **previous(target)}
    found["eyelids"] = {
        "file": file,
        "sheet": kept.name,
        "scale": fit["scale"],
        "match": fit["match"],
        **box,
    }
    target.write_text(json.dumps(found, indent=2) + "\n")
    print(target)
