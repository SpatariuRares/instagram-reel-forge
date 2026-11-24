"""One-off: the poses or the expressions of an outfit of the presenter from a ChatGPT sheet. It
needs magick, uvx (for rembg), numpy and Pillow, which the rest of the engine does not use."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import brand
from .brand import Presenter

# A pixel darker than this (in percent of white) is ink: the rest is the background.
INK = 94
# The white around each cut-out figure, and how much the pieces of the other figures are grown
# before whitening them, so their blurred edge does not stay.
MARGIN = 12
FRINGE = 2
# The names the sheets keep in the outfit folder, to redo the cut-outs (presenter.SHEETS).
POSE_SHEET = "foglio"
EXPRESSION_SHEET = "espressioni"


def outfit(sheet: Path, name: str) -> None:
    """The six poses of the outfit from its sheet, which stays in the folder as `foglio.*`."""
    presenter = required()
    cut(sheet, presenter.folder / name, presenter.poses, POSE_SHEET)


def expressions(sheet: Path, name: str, number: int) -> None:
    """The six half-length expressions of the sheet `number` (from 1), which stays in the outfit
    folder as `espressioni-<number>.*`."""
    presenter = required()
    if not 1 <= number <= len(presenter.expression_sheets):
        sys.exit(f"the brand pack has {len(presenter.expression_sheets)} expression sheets")
    sheets = presenter.expression_sheets
    cut(sheet, presenter.folder / name, sheets[number - 1], f"{EXPRESSION_SHEET}-{number}")


def required() -> Presenter:
    """The presenter of the brand pack; stops if it has none."""
    presenter = brand.current().presenter
    if presenter is None:
        sys.exit("the brand pack has no presenter ([presenter] in brand.toml)")
    return presenter


def cut(sheet: Path, target: Path, names: tuple[str, ...], keep: str) -> None:
    """From the ChatGPT sheet (3×2, the figures in the order of `names`, white background) the six
    figures, cut out with rembg and the model for illustrated characters. The sheet stays in the
    folder as `<keep>.*`, to redo them."""
    with tempfile.TemporaryDirectory() as tmp:
        tiles, cutout = Path(tmp) / "tiles", Path(tmp) / "cut"
        tiles.mkdir()
        pieces = split(sheet, tiles)
        subprocess.run(
            [
                *("uvx", "--python", "3.12", "--from", "rembg[cpu,cli]", "rembg"),
                *("p", "-m", "isnet-anime", str(tiles), str(cutout)),
            ],
            check=True,
        )
        target.mkdir(parents=True, exist_ok=True)
        for n, figure in enumerate(names):
            restore_marks(cutout / f"{n}.png", tiles / f"{n}.png", pieces[n])
            subprocess.run(
                [
                    "magick",
                    str(cutout / f"{n}.png"),
                    "-trim",
                    "+repage",
                    str(target / f"{figure}.png"),
                ],
                check=True,
            )
    if sheet.resolve() != (target / f"{keep}{sheet.suffix}").resolve():
        shutil.copy(sheet, target / f"{keep}{sheet.suffix}")
    print(target)


def split(sheet: Path, tiles: Path) -> list:
    """The six figures of the sheet in `tiles/<n>.png`, each cut along its outline and not along
    the cell: a hand or an object crossing into the next cell stays with its figure. Every piece
    of ink (the connected components of magick) goes to the cell of its centroid, so the detached
    marks too (a question mark, a light bulb); in the cut-out of a figure, the pieces of the
    others become white. Returns, for each cut-out, its pieces (the piece number per pixel, 0
    outside). Stops if a cell stays empty: two figures that touch end up in one."""
    import numpy as np  # only for the sheets: the engine stays without dependencies
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        mask, labelled = Path(tmp) / "mask.png", Path(tmp) / "labels.png"
        subprocess.run(
            [
                "magick",
                str(sheet),
                "-colorspace",
                "gray",
                "-threshold",
                f"{INK}%",
                "-negate",
                str(mask),
            ],
            check=True,
        )
        subprocess.run(
            ["magick", str(mask), "-connected-components", "8", "-depth", "16", str(labelled)],
            check=True,
        )
        ink = np.array(Image.open(mask).convert("L")) > 127
        labels = np.array(Image.open(labelled)).astype(np.int64)
    rgb = np.array(Image.open(sheet).convert("RGB"))
    h, w = labels.shape
    rows, cols = np.indices(labels.shape)
    flat = labels.ravel()
    count = np.maximum(np.bincount(flat), 1)
    centre_x = np.bincount(flat, cols.ravel()) / count
    centre_y = np.bincount(flat, rows.ravel()) / count
    cell_of = np.minimum(centre_y * 2 // h, 1).astype(int) * 3 + np.minimum(
        centre_x * 3 // w, 2
    ).astype(int)
    cells = np.where(ink, cell_of[labels], -1)
    pieces = []
    for n in range(6):
        mine = cells == n
        if not mine.any():
            raise SystemExit(f"{sheet}: figure {n + 1} is missing, or touches the next one")
        ys, xs = np.nonzero(mine)
        top, bottom = max(ys.min() - MARGIN, 0), min(ys.max() + MARGIN + 1, h)
        left, right = max(xs.min() - MARGIN, 0), min(xs.max() + MARGIN + 1, w)
        others = grown((cells >= 0) & ~mine, FRINGE)[top:bottom, left:right]
        tile = rgb[top:bottom, left:right].copy()
        tile[others & ~mine[top:bottom, left:right]] = 255
        Image.fromarray(tile).save(tiles / f"{n}.png")
        pieces.append(np.where(mine, labels + 1, 0)[top:bottom, left:right])
    return pieces


def restore_marks(cutout: Path, tile: Path, pieces) -> None:
    """Puts back the detached marks rembg drops because they are not the character (the light
    bulb, the hearts, a question mark): every ink piece of the figure that rembg removed almost
    entirely becomes opaque again, with the colours of the sheet and a pixel of soft edge."""
    import numpy as np
    from PIL import Image

    rgba = np.array(Image.open(cutout).convert("RGBA"))
    rgb = np.array(Image.open(tile).convert("RGB"))
    kept = rgba[..., 3] > 127
    for piece in np.unique(pieces[pieces > 0]):
        mark = pieces == piece
        if kept[mark].mean() >= 0.5:
            continue
        edge = grown(mark, 1) & ~mark & ~kept
        rgba[mark, :3], rgba[mark, 3] = rgb[mark], 255
        soft = 255 - rgb[edge].min(axis=1)
        rgba[edge, :3], rgba[edge, 3] = rgb[edge], np.maximum(rgba[edge, 3], soft)
    Image.fromarray(rgba).save(cutout)


def grown(mask, pixels: int):
    """The mask grown by `pixels` in every direction."""
    out = mask.copy()
    for _ in range(pixels):
        step = out.copy()
        step[1:] |= out[:-1]
        step[:-1] |= out[1:]
        step[:, 1:] |= out[:, :-1]
        step[:, :-1] |= out[:, 1:]
        out = step
    return out
