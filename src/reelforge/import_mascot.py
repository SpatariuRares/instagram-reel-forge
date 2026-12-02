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
mouths.py and eyelids.py, which render reads. The head is at the x, y of `blink-fit.json`, the
size of the mascot's face (`faces/blink.png` or `faces/neutral.png`) times its `scale`; without
the faces, the size of the pose times its `scale`. A talking pose needs mouths and eyelids (the
status of `init-presenter`): a pose without mouths, without a blink frame, or with a fit score
under the floor of mouths.py (`match`) is imported plain, without a fit file, and reported. It
prints what it did and the `[presenter]` values to paste into brand.toml, which it never edits.

For an imported pose the `sheet` fields of the fit file name the kept Talking Explainer source,
not a Mouth or Eyelid sheet: `../<outfit>-source/mouth-fit.json` for the mouths and
`../<outfit>-source/poses/<pose>-blink.png` for the eyelids, paths relative to the outfit folder.

It also brings over the rest of the mascot, when there: the faces (`faces/<name>.png`, without the
mouth faces `faces/mouth-<viseme>.png`) as expressions of the outfit, one PNG each under its name,
with the `expressions` value to paste; the effect stickers (`fx/<name>.png`) into `fx/` beside the
presenter folder, added to the stickers already there; and the sources of the cut (the files at
the top of the mascot folder: original sheets, manifest.json, the fit files, the review images;
and the blink frames) into `<outfit>-source/` beside the outfit folder. The full Talking Explainer
license (`LICENSE-talking-explainer.txt`, with its exceptions: the demo presenter artwork is not
MIT) goes into the outfit folder, `fx/` and `<outfit>-source/`. A mascot without faces/ or fx/
still imports.

The import is built in a staging folder inside the presenter folder and moved into place only
when all of it is there: a stop writes nothing. With `--force` the new outfit folder and
`<outfit>-source/` replace the earlier ones, so nothing of an earlier import stays.

Derived from mouth-fit.py and blink-fit.py of Talking Explainer
(https://github.com/brewed-ops/talking-explainer), MIT License, Copyright (c) 2026 Kenneth Villar
(docs/licenses/talking-explainer.txt): it reads their output.
"""

import contextlib
import json
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .eyelids import LAYOUT, PATCH
from .mouths import BELOW, CHANGE, MATCH, clamped, feather, window
from .outfit import required
from .presenter import VISEMES

# The blink frame of a pose: poses/<pose>-blink.png.
BLINK_SUFFIX = "-blink"
MOUTH_FIT, BLINK_FIT = "mouth-fit.json", "blink-fit.json"
# The faces of the mascot, whose size times the `scale` of blink-fit.json is the head on a pose.
FACES = ("faces/blink.png", "faces/neutral.png")
# The effect stickers (steam, sparkle burst, …): fx/ of the mascot, fx/ beside the presenter folder.
FX = "fx"
# The sources of the cut, kept beside the outfit folder, and the notice kept with them.
SOURCES = "{outfit}-source"
NOTICE_FILE = "LICENSE-talking-explainer.txt"
# The full Talking Explainer license, with its exceptions (the demo artwork is not MIT), shipped
# with the package; a copy of docs/licenses/talking-explainer.txt, which the tests compare.
NOTICE = Path(__file__).parent / "licenses" / "talking-explainer.txt"
# The mouth faces (`faces/mouth-<viseme>.png`), left out of the expressions.
MOUTH_FACE = "mouth-"


@dataclass(frozen=True)
class Pose:
    """A pose of the mascot, and why it stays plain (None when it talks)."""

    name: str
    plain_reason: str | None


def import_mascot(folder: Path, outfit: str, force: bool = False) -> None:
    """The outfit `outfit` of the presenter from the Talking Explainer mascot in `folder`. Stops
    with one line, writing nothing, on an existing outfit folder (unless `force`) or on a mascot
    missing a pose PNG, a mouth patch or a fit entry, or whose blink frame does not fit its pose.
    Everything is built in a staging folder inside the presenter folder and moved into place only
    once it is all there; with `force` the new outfit and sources replace the earlier ones."""
    presenter = required()
    target = presenter.folder / outfit
    kept_sources = presenter.folder / SOURCES.format(outfit=outfit)
    fx = presenter.folder.parent / FX
    if target.exists() and not force:
        sys.exit(f"outfit «{outfit}» already exists ({target}): add --force to import over it")
    poses, mouth_fit, blink_fit = read(folder)
    # The folders the staging needs that are not there yet, innermost first.
    created = [path for path in (presenter.folder, *presenter.folder.parents) if not path.exists()]
    presenter.folder.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix=f".{outfit}-import-", dir=presenter.folder) as tmp:
            staging = Path(tmp)
            built, built_sources, built_fx = staging / "outfit", staging / "source", staging / FX
            built.mkdir()
            for pose in poses:
                shutil.copy(folder / "poses" / f"{pose.name}.png", built / f"{pose.name}.png")
                if pose.plain_reason:
                    continue
                fit = talking(
                    folder,
                    built,
                    pose.name,
                    mouth_fit[pose.name],
                    blink_fit[pose.name],
                    f"../{kept_sources.name}",
                )
                fit_file = built / presenter.fit_file(outfit, pose.name).name
                fit_file.write_text(json.dumps(fit, indent=2) + "\n")
            faces = expressions(folder, built)
            notice(built)
            sources(folder, built_sources)
            stickers_found = stickers(folder, built_fx)
            # All built: into place, the earlier outfit and sources (with --force) swapped out.
            replace(built, target, staging / "earlier-outfit")
            replace(built_sources, kept_sources, staging / "earlier-source")
            if stickers_found is not None:  # fx/ is shared by the outfits: added to, not replaced
                shutil.copytree(built_fx, fx, dirs_exist_ok=True)
    except BaseException:
        for path in created:  # the folders made for the staging, left empty
            with contextlib.suppress(OSError):
                path.rmdir()
        raise
    kept_lines = [
        f"fx: {', '.join(stickers_found)} in {fx}"
        if stickers_found is not None
        else f"fx: none (the mascot has no {FX}/)",
        f"sources: {kept_sources}",
    ]
    print(target)
    print(summary(poses, outfit, faces, kept_lines))


def replace(built: Path, target: Path, earlier: Path) -> None:
    """`built` moved to `target`, an earlier `target` first moved aside to `earlier`."""
    if target.exists():
        target.rename(earlier)
    built.rename(target)


def expressions(folder: Path, target: Path) -> list[str] | None:
    """The faces of the mascot copied into the outfit folder as its expressions, one PNG each
    under its name, without the mouth faces; their names (None without faces/)."""
    faces = folder / "faces"
    if not faces.is_dir():
        return None
    names = sorted(png.stem for png in faces.glob("*.png") if not png.stem.startswith(MOUTH_FACE))
    for name in names:
        shutil.copy(faces / f"{name}.png", target / f"{name}.png")
    return names


def stickers(folder: Path, target: Path) -> list[str] | None:
    """The effect stickers of the mascot copied into `target`, with the Talking Explainer
    license; their names (None without fx/)."""
    if not (folder / FX).is_dir():
        return None
    names = sorted(png.stem for png in (folder / FX).glob("*.png"))
    target.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.copy(folder / FX / f"{name}.png", target / f"{name}.png")
    notice(target)
    return names


def sources(folder: Path, target: Path) -> None:
    """The sources of the cut copied into `target` under the names the fit files give (the
    original sheets, manifest.json, the fit files, the review images and the blink frames), with
    the Talking Explainer license."""
    (target / "poses").mkdir(parents=True, exist_ok=True)
    for file in [*folder.iterdir(), *(folder / "poses").glob(f"*{BLINK_SUFFIX}.png")]:
        if file.is_file():
            shutil.copy(file, target / file.relative_to(folder))
    notice(target)


def notice(target: Path) -> None:
    """The Talking Explainer license written into `target`, beside what came from the mascot."""
    shutil.copy(NOTICE, target / NOTICE_FILE)


def read(folder: Path) -> tuple[list[Pose], dict, dict]:
    """The poses of the mascot, each talking or plain with the reason, and its mouth-fit.json and
    blink-fit.json, each read once; stops on a missing pose PNG, mouth patch or fit entry."""
    if not (folder / "poses").is_dir():
        sys.exit(f"{folder}: not a Talking Explainer mascot (no poses/ folder)")
    mouth_fit, blink_fit = fits(folder)
    names = sorted(
        png.stem for png in (folder / "poses").glob("*.png") if not png.stem.endswith(BLINK_SUFFIX)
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
        blinks = (folder / "poses" / f"{name}{BLINK_SUFFIX}.png").is_file()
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
    return poses, mouth_fit, blink_fit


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


def talking(
    folder: Path, target: Path, pose: str, mouth: dict, blink: dict, source_dir: str
) -> dict:
    """The mouth patches and the eyelid patch of a talking pose, written into the outfit folder,
    and its fit file, whose `sheet` fields name the sources kept in `source_dir` (relative to the
    outfit folder)."""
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
    eyelids, box = eyelid(folder / "poses" / f"{pose}{BLINK_SUFFIX}.png", pixels, head)
    (target / file).parent.mkdir(parents=True, exist_ok=True)
    eyelids.save(target / file)
    return {
        "pose": pose,
        "sheet": f"{source_dir}/{MOUTH_FIT}",
        "scale": blink["scale"],
        "match": mouth["score"],
        "head": head,
        "mouths": mouths,
        "eyelids": {
            "file": file,
            "sheet": f"{source_dir}/poses/{pose}{BLINK_SUFFIX}.png",
            "scale": blink["scale"],
            "match": blink["score"],
            **box,
        },
    }


def head_box(folder: Path, blink: dict, shape: tuple) -> dict:
    """The head on the pose from blink-fit.json: at its x, y, the size of the mascot's face times
    its scale; without the faces, the size of the pose times its scale (the face drawn at the
    size of the pose), so the eyelids stay in a head-sized area. Inside the pose either way."""
    from PIL import Image

    height, width = shape[:2]
    x, y = round(blink["x"]), round(blink["y"])
    face = next((folder / name for name in FACES if (folder / name).is_file()), None)
    if face is None:
        size = (width, height)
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
    return clamped(shut[top:bottom, left:right], mask, pixels[..., 3], box), box


def summary(poses: list[Pose], outfit: str, faces: list[str] | None, kept_lines: list[str]) -> str:
    """What the import made of each pose, of the faces (None without faces/) and the lines of
    what else it kept, and the `[presenter]` values to paste."""
    lines = []
    for pose in poses:
        if pose.plain_reason:
            lines.append(f"plain: {pose.name} ({pose.plain_reason})")
        else:
            lines.append(f"talking: {pose.name} (mouths and eyelids)")
    if faces is None:
        lines.append("expressions: none (the mascot has no faces/)")
    else:
        lines.append(f"expressions: {', '.join(faces) or 'none (only mouth faces in faces/)'}")
    lines += kept_lines
    talking_poses = [pose.name for pose in poses if not pose.plain_reason]
    lines += [
        "",
        "# paste into brand.toml, beside folder and base_outfit:",
        "[presenter]",
        f"poses = {json.dumps([pose.name for pose in poses])}",
    ]
    if faces:
        lines.append(f"expressions = [{json.dumps(faces)}]")
    if talking_poses:
        lines += ["", "[presenter.talking]", f"{outfit} = {json.dumps(talking_poses)}"]
    return "\n".join(lines)
