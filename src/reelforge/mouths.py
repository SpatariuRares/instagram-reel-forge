"""One-off: the mouth patches of one talking pose from its mouth sheet, for the lip sync of the
presenter. Like outfit.py it needs numpy and Pillow (the `outfit` extra), which the rest of the
engine does not use; it needs neither magick nor rembg.

The mouth sheet is a 4×2 grid of equal cells on a white background, one head per cell at the
angle of the pose (not front-facing), the same head at the same size in every cell, only the
mouth changing:

    neutral   closed   small   open
    wide      round    fv      (empty)

`neutral` is the head as it is drawn on the pose; `closed` is M, B, P; `small` slightly open;
`open` A; `wide` E with the teeth; `round` O, U; `fv` the top teeth on the lower lip (F, V). The
eighth cell is not read. `mouths(sheet, outfit, pose)` finds the window where the mouths differ
from the neutral head, finds the neutral head on the pose, and writes into the outfit folder:

    mouths/<pose>/<viseme>.png   # the six patches, RGBA, feathered, at the size of the pose
    mouth-fit-<pose>.json        # where they go, in pose pixels (below)
    mouth-sheet-<pose>.<ext>     # the sheet, kept to redo the cut

    {"pose": "explain", "sheet": "mouth-sheet-explain.png", "scale": 0.5, "match": 0.97,
     "head": {"x": 90, "y": 40, "w": 75, "h": 75},
     "mouths": {"closed": {"file": "mouths/explain/closed.png", "x": 113, "y": 85, "w": 29,
                           "h": 19}, …}}

`x`, `y` are the top left corner of the patch on the pose PNG as it is on disk (not mirrored),
`w`, `h` its size; `scale` is the size of the pose's head over the sheet's, `match` how well the
neutral head was found on the pose (normalized cross-correlation, from 0.5 to 1).

Derived from mouth-fit.py of Talking Explainer (https://github.com/brewed-ops/talking-explainer),
MIT License, Copyright (c) 2026 Kenneth Villar: the mouth window from the union of the mouth
differences, its elliptical feather, the skin matching on a ring and the alpha clamped to the
pose. Reimplemented with numpy and Pillow only (no scipy), reading one sheet in place of the cut
faces, and finding the head on the pose by itself (normalized cross-correlation over scales).
"""

import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from .outfit import INK, grown, required
from .presenter import VISEMES

# The cells of the sheet: the neutral head, then the visemes of the lip sync with a patch.
CELLS = ("neutral", *VISEMES)
COLUMNS, ROWS = 4, 2
# The sheet kept in the outfit folder, beside the fit file (presenter.SHEETS leaves both out).
MOUTH_SHEET = "mouth-sheet-{pose}"
# A colour difference above this (0-255, on any channel) is a mouth that changes.
CHANGE = 60
# The mouth is in the lower part of the head, below the eyes.
BELOW = 0.5
# The white kept around each head of the sheet, and how far a head is moved to align it to the
# neutral one.
MARGIN, ALIGN = 6, 8
# The window around the mouths, grown from their box; its feather, in fractions of its radius.
GROW_Y, GROW_X, FEATHER = 1.45, 1.35, 0.28
# The head on the pose: its upper half at least this fraction of the pose's height (smaller
# templates match any eye or button), searched at first on a copy of the pose this many pixels
# long, with this many scales; then the least match accepted.
HEAD = 1 / 24
SEARCH = 400
STEPS = 80
MATCH = 0.5


@dataclass(frozen=True)
class Layout:
    """A sheet of heads to cut patches from: its cells (the neutral head first), its grid, how
    the message of an empty cell describes it, whether the patches are on the upper half of the
    head (the eyes) or on the lower one (the mouth), and what they are, for the messages."""

    cells: tuple[str, ...]
    columns: int
    rows: int
    described: str
    upper: bool
    what: str


MOUTH_LAYOUT = Layout(
    CELLS,
    COLUMNS,
    ROWS,
    f"a mouth sheet is a 4×2 grid of the same head on white, {', '.join(CELLS)} and an empty cell",
    False,
    "the mouths",
)


def mouths(sheet: Path, outfit: str, pose: str) -> None:
    """The six mouth patches of `pose` in the outfit `outfit`, and its fit file, from `sheet`."""
    presenter = required()
    if pose not in presenter.poses:
        sys.exit(f"the brand pack has no pose «{pose}» (presenter.poses of brand.toml)")
    folder = presenter.folder / outfit
    if not (folder / f"{pose}.png").is_file():
        sys.exit(f"outfit «{outfit}» without the pose {pose} ({folder})")
    fit, patches = fitted(sheet, folder / f"{pose}.png")
    (folder / "mouths" / pose).mkdir(parents=True, exist_ok=True)
    kept = folder / f"{MOUTH_SHEET.format(pose=pose)}{sheet.suffix}"
    eyelids = previous(presenter.fit_file(outfit, pose)).get("eyelids")
    fit = {"pose": pose, "sheet": kept.name, **fit, "mouths": {}}
    for viseme, (patch, box) in zip(VISEMES, patches, strict=True):
        file = f"mouths/{pose}/{viseme}.png"
        patch.save(folder / file)
        fit["mouths"][viseme] = {"file": file, **box}
    if eyelids is not None:  # the eyelids of the pose (eyelids.py) stay
        fit["eyelids"] = eyelids
    if sheet.resolve() != kept.resolve():
        shutil.copy(sheet, kept)
    target = presenter.fit_file(outfit, pose)
    target.write_text(json.dumps(fit, indent=2) + "\n")
    print(target)


def previous(fit: Path) -> dict:
    """The fit file already written for a pose; empty without one or if it cannot be read."""
    try:
        found = json.loads(fit.read_text())
    except OSError, ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def fitted(sheet: Path, pose: Path, layout: Layout = MOUTH_LAYOUT) -> tuple[dict, list]:
    """The fit of the patches of `sheet` on `pose` (scale, match, head) and, per cell after the
    neutral head, its patch (a PIL image) and its box in pose pixels. Stops if the sheet cannot be
    read."""
    import numpy as np  # only for the sheets: the engine stays without dependencies
    from PIL import Image, UnidentifiedImageError

    try:
        rgb = np.array(Image.open(sheet).convert("RGB")).astype(np.float64)
    except OSError, UnidentifiedImageError:
        raise SystemExit(f"{sheet}: not an image") from None
    heads = cut_heads(sheet, rgb, layout)
    neutral = heads[0]
    top, bottom, left, right = window(sheet, neutral, heads[1:], layout)
    on_pose = np.array(Image.open(pose).convert("RGBA")).astype(np.float64)
    alpha = on_pose[..., 3] / 255
    flat = on_pose[..., :3] * alpha[..., None] + 255 * (1 - alpha[..., None])
    # The head is found by its upper part, hair and eyes: below it the pose has a neck and a
    # body the sheet does not have, and the mouth there may differ.
    h, w = neutral.shape[:2]
    upper = grey(neutral)[MARGIN : int(h * BELOW), MARGIN : w - MARGIN]
    x, y, scale, match = located(upper, grey(flat))
    x, y = x - MARGIN * scale, y - MARGIN * scale
    if match < MATCH:
        raise SystemExit(
            f"{pose}: the neutral head of {sheet} is not on the pose (match {match:.2f}, "
            f"needs {MATCH})"
        )
    box = {
        "x": round(x + left * scale),
        "y": round(y + top * scale),
        "w": max(round((right - left) * scale), 1),
        "h": max(round((bottom - top) * scale), 1),
    }
    mask, ring = feather(bottom - top, right - left)
    patches = []
    for head in heads[1:]:
        piece = head[top:bottom, left:right]
        piece = skin_matched(piece, ring, on_pose, box)
        patches.append((clamped(piece, mask, on_pose[..., 3], box), box))
    head = {"x": round(x), "y": round(y), "w": round(w * scale), "h": round(h * scale)}
    fit = {"scale": round(scale, 4), "match": round(match, 4), "head": head}
    return fit, patches


def cut_heads(sheet: Path, rgb, layout: Layout = MOUTH_LAYOUT) -> list:
    """The heads of the sheet, all the size of the neutral one and aligned to it by translation
    on the half of the head without the patches. Stops on an empty cell."""
    import numpy as np

    h, w = rgb.shape[:2]
    ink = grey(rgb) < INK * 255 / 100
    boxes = []
    columns, rows = layout.columns, layout.rows
    for n, name in enumerate(layout.cells):
        row, column = divmod(n, columns)
        top, left = row * h // rows, column * w // columns
        cell = ink[top : (row + 1) * h // rows, left : (column + 1) * w // columns]
        if not cell.any():
            raise SystemExit(f"{sheet}: cell {n + 1} ({name}) is empty: {layout.described}")
        ys, xs = np.nonzero(cell)
        boxes.append((top + ys.min(), top + ys.max() + 1, left + xs.min(), left + xs.max() + 1))
    pad = MARGIN + ALIGN + max(h, w)
    padded = np.pad(rgb, ((pad, pad), (pad, pad), (0, 0)), constant_values=255)
    top, bottom, left, right = boxes[0]
    size = (bottom - top + 2 * MARGIN, right - left + 2 * MARGIN)

    def crop(y: int, x: int):
        return padded[pad + y : pad + y + size[0], pad + x : pad + x + size[1]]

    neutral = crop(top - MARGIN, left - MARGIN)
    middle = int(size[0] * BELOW)
    steady = slice(middle, None) if layout.upper else slice(0, middle)
    upper = grey(neutral)[steady]
    heads = [neutral]
    for top, _, left, _ in boxes[1:]:
        y0, x0 = top - MARGIN, left - MARGIN
        tries = [
            (y0 + dy, x0 + dx) for dy in range(-ALIGN, ALIGN + 1) for dx in range(-ALIGN, ALIGN + 1)
        ]
        y, x = min(
            tries,
            key=lambda at: np.abs(grey(crop(*at))[steady] - upper).mean(),
        )
        heads.append(crop(y, x))
    return heads


def window(
    sheet: Path, neutral, mouths: list, layout: Layout = MOUTH_LAYOUT
) -> tuple[int, int, int, int]:
    """The window of the patches on the heads (top, bottom, left, right): the box of the pixels
    where a head differs from the neutral one, below the eyes for the mouths (above the middle
    of the head for the eyes), grown so its feather stays on the skin around. Stops if no head
    differs."""
    import numpy as np

    h, w = neutral.shape[:2]
    changed = np.zeros((h, w), bool)
    for head in mouths:
        changed |= np.abs(head - neutral).max(axis=2) > CHANGE
    if layout.upper:
        changed[int(h * BELOW) :] = False
    else:
        changed[: int(h * BELOW)] = False
    changed = grown(~grown(~changed, 1), 1)  # an opening: the stray pixels of the edges go
    if not changed.any():
        raise SystemExit(f"{sheet}: {layout.what} do not differ from the neutral head (cell 1)")
    ys, xs = np.nonzero(changed)
    cy, cx = (ys.min() + ys.max() + 1) / 2, (xs.min() + xs.max() + 1) / 2
    hh = (ys.max() + 1 - ys.min()) / 2 * GROW_Y + 0.02 * h
    hw = (xs.max() + 1 - xs.min()) / 2 * GROW_X + 0.02 * w
    return (
        max(int(cy - hh), 0),
        min(int(np.ceil(cy + hh)), h),
        max(int(cx - hw), 0),
        min(int(np.ceil(cx + hw)), w),
    )


def feather(h: int, w: int) -> tuple:
    """The elliptical mask of a window of h×w (1 inside, fading to 0 at its edge) and the ring
    just inside its edge where the skin is sampled."""
    import numpy as np

    ys, xs = np.indices((h, w))
    r = np.sqrt(((ys + 0.5 - h / 2) / (h / 2)) ** 2 + ((xs + 0.5 - w / 2) / (w / 2)) ** 2)
    return np.clip((1 - r) / FEATHER, 0, 1), (r > 0.85) & (r < 1)


def clamped(piece, mask, pose_alpha, box: dict):
    """The patch (a PIL image) from `piece`, the window cut from a head (RGB, or RGBA keeping its
    own alpha): the feather `mask` as its alpha, resized to the box on the pose and clamped to the
    alpha of the pose under it."""
    import numpy as np
    from PIL import Image

    alpha = mask * 255 if piece.shape[2] == 3 else np.minimum(piece[..., 3], mask * 255)
    rgba = np.dstack([piece[..., :3], alpha]).clip(0, 255).astype(np.uint8)
    image = Image.fromarray(rgba, "RGBA").resize((box["w"], box["h"]), Image.LANCZOS)
    pixels = np.array(image)
    pixels[..., 3] = np.minimum(pixels[..., 3], under_box(pose_alpha, box))
    return Image.fromarray(pixels, "RGBA")


def skin_matched(piece, ring, on_pose, box: dict):
    """The patch with its colours scaled so the skin of its ring matches the skin of the pose
    under it: a sheet drawn in other light does not show its edge."""
    import numpy as np
    from PIL import Image

    h, w = piece.shape[:2]
    under = under_box(on_pose, box)
    under = np.array(Image.fromarray(under.astype(np.uint8), "RGBA").resize((w, h)))
    skin = ring & (under[..., 3] > 127)
    if skin.sum() < 8:
        return piece
    ratio = np.median(under[skin][:, :3], axis=0) / np.maximum(np.median(piece[skin], axis=0), 1)
    return piece * np.clip(ratio, 0.5, 2)


def under_box(image, box: dict):
    """The part of the pose under the box, transparent where the box leaves the pose."""
    import numpy as np

    h, w = image.shape[:2]
    pad = max(box["w"], box["h"], 1)
    padded = np.pad(image, ((pad, pad), (pad, pad)) + ((0, 0),) * (image.ndim - 2))
    top, left = box["y"] + pad, box["x"] + pad
    return padded[top : top + box["h"], left : left + box["w"]]


def located(template, image) -> tuple[float, float, float, float]:
    """Where the head `template` is on `image` (x, y of its top left corner), at which scale,
    and how well it matches: first over the scales on a small copy of the image, then at full
    size around the best."""
    import numpy as np

    small = max(max(image.shape) / SEARCH, 1)
    reduced = resized(image, 1 / small)
    best = (-1.0, 0.0, 0.0, 1.0)
    least = HEAD * image.shape[0] / template.shape[0]
    most = min(image.shape[0] / template.shape[0], image.shape[1] / template.shape[1])
    for scale in np.geomspace(least, max(most, least), STEPS):
        found = best_match(resized(template, scale / small), reduced)
        if found and found[0] > best[0]:
            best = (found[0], found[1] * small, found[2] * small, scale)
    _, y, x, coarse = best
    if best[0] < 0:
        return 0.0, 0.0, 1.0, -1.0
    best = (-1.0, y, x, coarse)
    reach = int(np.ceil(2 * small)) + 2
    for scale in coarse * np.linspace(0.95, 1.05, 11):
        piece = resized(template, scale)
        top, left = max(int(y) - reach, 0), max(int(x) - reach, 0)
        area = image[top : int(y) + piece.shape[0] + reach, left : int(x) + piece.shape[1] + reach]
        found = best_match(piece, area)
        if found and found[0] > best[0]:
            best = (found[0], top + found[1], left + found[2], scale)
    match, y, x, scale = best
    return float(x), float(y), float(scale), float(match)


def best_match(template, image) -> tuple[float, int, int] | None:
    """The best normalized cross-correlation of `template` over `image`, with its row and
    column; None when the template does not fit or is flat."""
    import numpy as np

    th, tw = template.shape
    h, w = image.shape
    if th < 8 or tw < 8 or th > h or tw > w:
        return None
    t = template - template.mean()
    norm = np.sqrt((t**2).sum())
    if norm == 0:
        return None
    spectrum = np.fft.rfft2(image) * np.conj(np.fft.rfft2(t, s=(h, w)))
    products = np.fft.irfft2(spectrum, s=(h, w))[: h - th + 1, : w - tw + 1]
    sums, squares = window_sums(image, th, tw), window_sums(image**2, th, tw)
    spread = np.sqrt(np.maximum(squares - sums**2 / (th * tw), 0))
    score = np.where(spread > 1e-6 * norm, products / np.maximum(spread * norm, 1e-12), -1)
    row, column = np.unravel_index(np.argmax(score), score.shape)
    return float(score[row, column]), int(row), int(column)


def window_sums(image, th: int, tw: int):
    """The sum of `image` in every th×tw window, by its top left corner."""
    import numpy as np

    total = np.pad(image.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return total[th:, tw:] - total[:-th, tw:] - total[th:, :-tw] + total[:-th, :-tw]


def resized(image, factor: float):
    """A grey image resized by `factor`."""
    import numpy as np
    from PIL import Image

    h, w = image.shape
    size = (max(round(w * factor), 1), max(round(h * factor), 1))
    return np.array(Image.fromarray(image.astype(np.float32), "F").resize(size, Image.BILINEAR))


def grey(rgb):
    """The grey of an RGB image (0-255)."""
    return rgb[..., :3] @ [0.299, 0.587, 0.114]
