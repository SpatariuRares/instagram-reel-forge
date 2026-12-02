"""One-off: an outfit of the presenter from a Talking Explainer mascot folder, without drawing or
cutting any sheet and without the Image Provider. Like mouths.py it needs numpy and Pillow (the
`outfit` extra).

The mascot folder, as Talking Explainer writes it:

    poses/<pose>.png              # one PNG per pose
    poses/<pose>-blink.png        # optional: the same pose with the eyes closed
    mouths/<pose>/<viseme>.png    # the six mouth patches of a talking pose (presenter.VISEMES)
    mouth-fit.json                # {pose: {x, y, w, h, score}}: the mouth window on the pose
    blink-fit.json                # {pose: {x, y, scale, score, blink}}: the head on the pose

`import_mascot(folder, outfit)` writes into the outfit folder of the presenter every pose PNG as
it is, and for each talking pose its six mouth patches (`mouths/<pose>/<viseme>.png`, reused as
they are, at the window of `mouth-fit.json`), its eyelid patch (`eyelids/<pose>.png`, where the
blink frame differs from the pose inside the head of `blink-fit.json`, feathered and clamped to
the pose as `reelforge eyelids` does) and its fit file `mouth-fit-<pose>.json` in the format of
mouths.py and eyelids.py, which render reads. A talking pose needs mouths and eyelids (the status
of `init-presenter`): a pose without mouths, without a blink frame, or with a fit score under the
floor of mouths.py (`match`) is imported plain, without a fit file, and reported. It prints what
it did and the `[presenter]` values to paste into brand.toml, which it never edits.

Derived from mouth-fit.py and blink-fit.py of Talking Explainer
(https://github.com/brewed-ops/talking-explainer), MIT License, Copyright (c) 2026 Kenneth Villar
(docs/licenses/talking-explainer.txt): it reads their output.
"""

import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from .eyelids import LAYOUT, PATCH
from .mouths import BELOW, CHANGE, MATCH, feather, under_box, window
from .outfit import required
from .presenter import VISEMES

BLINK = "{pose}-blink"
MOUTH_FIT, BLINK_FIT = "mouth-fit.json", "blink-fit.json"
# The faces of the mascot, whose size times the `scale` of blink-fit.json is the head on a pose.
FACES = ("faces/blink.png", "faces/neutral.png")


@dataclass(frozen=True)
class Pose:
    """A pose of the mascot, and why it stays plain (None when it talks)."""

    name: str
    plain: str | None


def import_mascot(folder: Path, outfit: str, force: bool = False) -> None:
    """The outfit `outfit` of the presenter from the Talking Explainer mascot in `folder`. Stops
    with one line, writing nothing, on an existing outfit folder (unless `force`) or on a mascot
    missing a pose PNG, a mouth patch or a fit entry."""
    presenter = required()
    target = presenter.folder / outfit
    if target.exists() and not force:
        sys.exit(f"outfit «{outfit}» already exists ({target}): add --force to import over it")
    poses = read(folder)
    target.mkdir(parents=True, exist_ok=True)
    mouth_fit, blink_fit = fits(folder)
    for pose in poses:
        shutil.copy(folder / "poses" / f"{pose.name}.png", target / f"{pose.name}.png")
        fit_file = presenter.fit_file(outfit, pose.name)
        if pose.plain:
            fit_file.unlink(missing_ok=True)  # a pose that talked before an import with --force
            continue
        fit = talking(folder, target, pose.name, mouth_fit[pose.name], blink_fit[pose.name])
        fit_file.write_text(json.dumps(fit, indent=2) + "\n")
    print(target)
    print(summary(poses, outfit))


def read(folder: Path) -> list[Pose]:
    """The poses of the mascot, each talking or plain with the reason; stops on a missing pose
    PNG, mouth patch or fit entry."""
    if not (folder / "poses").is_dir():
        sys.exit(f"{folder}: not a Talking Explainer mascot (no poses/ folder)")
    mouth_fit, blink_fit = fits(folder)
    names = sorted(
        png.stem
        for png in (folder / "poses").glob("*.png")
        if not png.stem.endswith(BLINK.format(pose=""))
    )
    mouths = folder / "mouths"
    with_mouths = (
        sorted(path.name for path in mouths.iterdir() if path.is_dir()) if mouths.is_dir() else []
    )
    for name in sorted({*with_mouths, *mouth_fit, *blink_fit}):
        if name not in names:
            sys.exit(f"{folder}: no pose PNG poses/{name}.png")
    for name in mouth_fit:
        if name not in with_mouths:
            sys.exit(f"{folder}: no mouth patches mouths/{name}/ for {name} of {MOUTH_FIT}")
    poses = []
    for name in names:
        if name not in with_mouths:
            poses.append(Pose(name, "no mouths"))
            continue
        for viseme in VISEMES:
            if not (mouths / name / f"{viseme}.png").is_file():
                sys.exit(f"{folder}: no mouth patch mouths/{name}/{viseme}.png")
        if name not in mouth_fit:
            sys.exit(f"{folder}: {MOUTH_FIT} has no entry for {name}")
        blinks = (folder / "poses" / f"{BLINK.format(pose=name)}.png").is_file()
        if blinks and name not in blink_fit:
            sys.exit(f"{folder}: {BLINK_FIT} has no entry for {name}")
        score = min(mouth_fit[name]["score"], blink_fit[name]["score"] if blinks else 1)
        if not blinks:
            poses.append(Pose(name, "no blink frame"))
        elif not blink_fit[name].get("blink", True):
            poses.append(Pose(name, f"blink false in {BLINK_FIT}"))
        elif score < MATCH:
            poses.append(Pose(name, f"fit score {score} under {MATCH}"))
        else:
            poses.append(Pose(name, None))
    return poses


def fits(folder: Path) -> tuple[dict, dict]:
    """mouth-fit.json and blink-fit.json of the mascot, each empty when the file is not there;
    stops on one that is not a table of poses."""
    found = []
    for name in (MOUTH_FIT, BLINK_FIT):
        file = folder / name
        if not file.is_file():
            found.append({})
            continue
        try:
            table = json.loads(file.read_text())
        except (OSError, ValueError) as error:
            sys.exit(f"{file}: not JSON ({error})")
        if not isinstance(table, dict) or not all(
            isinstance(entry, dict) and "score" in entry for entry in table.values()
        ):
            sys.exit(f"{file}: not a table pose = {{x, y, …, score}}")
        found.append(table)
    return found[0], found[1]


def talking(folder: Path, target: Path, pose: str, mouth: dict, blink: dict) -> dict:
    """The mouth patches and the eyelid patch of a talking pose, written into the outfit folder,
    and its fit file."""
    import numpy as np
    from PIL import Image

    with Image.open(folder / "poses" / f"{pose}.png") as on_pose:
        pixels = np.array(on_pose.convert("RGBA")).astype(np.float64)
    (target / "mouths" / pose).mkdir(parents=True, exist_ok=True)
    mouths = {}
    for viseme in VISEMES:
        file = f"mouths/{pose}/{viseme}.png"
        source = folder / file
        with Image.open(source) as patch:
            if patch.size == (pixels.shape[1], pixels.shape[0]):
                # A patch the size of the pose: its opaque box, where it is on the pose.
                patch = patch.convert("RGBA")
                left, top, right, bottom = patch.getbbox() or (0, 0, 1, 1)
                patch.crop((left, top, right, bottom)).save(target / file)
                box = {"x": left, "y": top, "w": right - left, "h": bottom - top}
            else:
                shutil.copy(source, target / file)
                box = {"x": mouth["x"], "y": mouth["y"], "w": patch.width, "h": patch.height}
        mouths[viseme] = {"file": file, **box}
    head = head_box(folder, blink, pixels.shape)
    file = PATCH.format(pose=pose)
    eyelids, box = eyelid(folder / "poses" / f"{BLINK.format(pose=pose)}.png", pixels, head)
    (target / file).parent.mkdir(parents=True, exist_ok=True)
    eyelids.save(target / file)
    return {
        "pose": pose,
        "sheet": MOUTH_FIT,
        "scale": blink["scale"],
        "match": mouth["score"],
        "head": head,
        "mouths": mouths,
        "eyelids": {
            "file": file,
            "sheet": f"poses/{BLINK.format(pose=pose)}.png",
            "scale": blink["scale"],
            "match": blink["score"],
            **box,
        },
    }


def head_box(folder: Path, blink: dict, shape: tuple) -> dict:
    """The head on the pose from blink-fit.json: at its x, y, the size of the mascot's face times
    its scale; without the faces, as far as the pose goes."""
    from PIL import Image

    height, width = shape[:2]
    x, y = round(blink["x"]), round(blink["y"])
    face = next((folder / name for name in FACES if (folder / name).is_file()), None)
    if face is None:
        w, h = width - x, height - y
    else:
        with Image.open(face) as image:
            size = image.size
        w, h = round(size[0] * blink["scale"]), round(size[1] * blink["scale"])
    return {"x": x, "y": y, "w": max(min(w, width - x), 1), "h": max(min(h, height - y), 1)}


def eyelid(blink_file: Path, pixels, head: dict) -> tuple:
    """The eyelid patch (a PIL image) and its box in pose pixels: where the blink frame differs
    from the pose inside the upper half of the head, in the window of mouths.py, feathered and
    clamped to the pose. Stops on a blink frame of another size or with no closed eyes."""
    import numpy as np
    from PIL import Image

    with Image.open(blink_file) as image:
        closed = np.array(image.convert("RGBA")).astype(np.float64)
    if closed.shape != pixels.shape:
        sys.exit(f"{blink_file}: not the size of its pose")
    x, y, w, h = head["x"], head["y"], head["w"], head["h"]
    open_eyes, shut = pixels[y : y + h, x : x + w], closed[y : y + h, x : x + w]
    upper = np.abs(shut - open_eyes).max(axis=2)[: int(h * BELOW)]
    if not (upper > CHANGE).any():
        sys.exit(f"{blink_file}: the eyes do not differ from the pose in the head of {BLINK_FIT}")
    top, bottom, left, right = window(blink_file, open_eyes, [shut], LAYOUT)
    box = {"x": x + left, "y": y + top, "w": right - left, "h": bottom - top}
    mask, _ = feather(bottom - top, right - left)
    patch = shut[top:bottom, left:right].copy()
    patch[..., 3] = np.minimum(patch[..., 3], mask * 255)
    patch[..., 3] = np.minimum(patch[..., 3], under_box(pixels[..., 3], box))
    return Image.fromarray(patch.clip(0, 255).astype(np.uint8), "RGBA"), box


def summary(poses: list[Pose], outfit: str) -> str:
    """What the import made of each pose, and the `[presenter]` values to paste."""
    lines = []
    for pose in poses:
        if pose.plain:
            lines.append(f"plain: {pose.name} ({pose.plain})")
        else:
            lines.append(f"talking: {pose.name} (mouths and eyelids)")
    talking_poses = [pose.name for pose in poses if not pose.plain]
    lines += [
        "",
        "# paste into brand.toml, beside folder and base_outfit:",
        "[presenter]",
        f"poses = {json.dumps([pose.name for pose in poses])}",
    ]
    if talking_poses:
        lines += ["", "[presenter.talking]", f"{outfit} = {json.dumps(talking_poses)}"]
    return "\n".join(lines)
