"""The mouth fit: the mouth patches of a talking pose cut from its mouth sheet."""

import dataclasses
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import brand, mouths
from reelforge.brand import Presenter

EXTRA = importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL")
SKIN, INK = (236, 196, 168), (30, 20, 20)
# The mouths of the sheet, as boxes of the head (fractions of its size), from the neutral one.
SHAPES = {
    "neutral": (0.42, 0.71, 0.58, 0.73),
    "closed": (0.40, 0.70, 0.60, 0.74),
    "small": (0.44, 0.68, 0.56, 0.76),
    "open": (0.42, 0.66, 0.58, 0.80),
    "wide": (0.36, 0.68, 0.64, 0.78),
    "round": (0.45, 0.66, 0.55, 0.80),
    "fv": (0.40, 0.69, 0.60, 0.75),
}


def draw_head(pixels, left: int, top: int, size: int, mouth: str) -> None:
    """A round head of `size` pixels at (left, top): skin, hair, two eyes and the mouth `mouth`."""
    import numpy as np

    rows, cols = np.indices(pixels.shape[:2])
    y, x = (rows - top) / size, (cols - left) / size

    def disc(cy: float, cx: float, r: float):
        return (y - cy) ** 2 + (x - cx) ** 2 < r**2

    face = disc(0.5, 0.5, 0.45)
    pixels[face] = SKIN
    pixels[face & (y < 0.25)] = (90, 50, 30)
    pixels[disc(0.42, 0.35, 0.06) | disc(0.42, 0.65, 0.06)] = INK
    pixels[disc(0.40, 0.37, 0.02) | disc(0.40, 0.67, 0.02)] = (255, 255, 255)
    x0, y0, x1, y1 = SHAPES[mouth]
    pixels[(x >= x0) & (x < x1) & (y >= y0) & (y < y1)] = (150, 30, 40)
    if mouth == "fv":
        pixels[(x >= x0) & (x < x1) & (y >= y0) & (y < y0 + 0.02)] = (250, 250, 250)


def write_sheet(path: Path, empty: str | None = None) -> None:
    """A white 4×2 sheet of 200-pixel cells, a 150-pixel head per cell in the mouth sheet
    order, each a little off the centre of its cell; the cell of `empty` stays white."""
    import numpy as np
    from PIL import Image

    pixels = np.full((400, 800, 3), 255, np.uint8)
    for n, mouth in enumerate(mouths.CELLS):
        if mouth != empty:
            nudge = (n * 3) % 7 - 3
            draw_head(pixels, 200 * (n % 4) + 25 + nudge, 200 * (n // 4) + 25 - nudge, 150, mouth)
    Image.fromarray(pixels).save(path)


def write_pose(path: Path) -> None:
    """A 260×420 pose on a transparent background: a body and, at (90, 40), a 75-pixel head
    (half the size of the sheet's) with the neutral mouth."""
    import numpy as np
    from PIL import Image

    pixels = np.full((420, 260, 3), 255, np.uint8)
    pixels[110:400, 60:200] = (60, 90, 160)
    draw_head(pixels, 90, 40, 75, "neutral")
    alpha = np.where((pixels != 255).any(axis=2), 255, 0).astype(np.uint8)
    Image.fromarray(np.dstack([pixels, alpha]), "RGBA").save(path)


@unittest.skipUnless(EXTRA, "needs numpy and Pillow (the outfit extra)")
class MouthsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.outfit = self.tmp / "presentatrice/base"
        self.outfit.mkdir(parents=True)
        write_pose(self.outfit / "spiega.png")
        self.sheet = self.tmp / "bocche.png"
        pack = brand.Brand(self.tmp, "Lanterna", self.tmp, self.tmp, (), None)
        presenter = Presenter(self.tmp / "presentatrice", "base", ("ciao", "spiega"), (), {})
        pack = dataclasses.replace(pack, presenter=presenter)
        self.enterContext(mock.patch.object(brand, "current", lambda: pack))

    def cut(self, pose: str = "spiega") -> dict:
        with mock.patch("builtins.print"):
            mouths.mouths(self.sheet, "base", pose)
        return json.loads((self.outfit / f"mouth-fit-{pose}.json").read_text())

    def test_the_six_mouths_go_over_the_mouth_of_the_pose(self) -> None:
        from PIL import Image

        write_sheet(self.sheet)
        fit = self.cut()
        self.assertEqual(list(fit["mouths"]), ["closed", "small", "open", "wide", "round", "fv"])
        # The head of the pose is half the one of the sheet; its mouth is centred at (127.5, 94).
        self.assertAlmostEqual(fit["scale"], 0.5, delta=0.03)
        for viseme, patch in fit["mouths"].items():
            with self.subTest(viseme):
                image = Image.open(self.outfit / patch["file"])
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.size, (patch["w"], patch["h"]))
                self.assertAlmostEqual(patch["x"] + patch["w"] / 2, 127.5, delta=3)
                self.assertAlmostEqual(patch["y"] + patch["h"] / 2, 94, delta=3)
                # The patch covers the widest mouth (0.28 of the head) and stays on the face.
                self.assertTrue(75 * 0.28 <= patch["w"] <= 75 * 0.7, patch)
        self.assertEqual(fit["mouths"]["open"]["file"], "mouths/spiega/open.png")

    def test_the_sheet_stays_in_the_outfit_folder_to_redo_the_cut(self) -> None:
        write_sheet(self.sheet)
        fit = self.cut()
        self.assertEqual(fit["sheet"], "mouth-sheet-spiega.png")
        kept = self.outfit / "mouth-sheet-spiega.png"
        self.assertEqual(kept.read_bytes(), self.sheet.read_bytes())
        # Cutting again from the kept sheet gives the same fit.
        self.sheet = kept
        self.assertEqual(self.cut(), fit)

    def test_an_unknown_pose_stops(self) -> None:
        write_sheet(self.sheet)
        with self.assertRaises(SystemExit) as stop:
            self.cut("vola")
        self.assertEqual(
            stop.exception.code, "the brand pack has no pose «vola» (presenter.poses of brand.toml)"
        )

    def test_a_sheet_with_an_empty_cell_stops_naming_the_layout(self) -> None:
        write_sheet(self.sheet, empty="round")
        with self.assertRaises(SystemExit) as stop:
            self.cut()
        message = str(stop.exception.code)
        self.assertIn("cell 6 (round) is empty", message)
        self.assertIn("4×2", message)
        self.assertNotIn("\n", message)
        self.assertFalse((self.outfit / "mouth-fit-spiega.json").exists())

    def test_a_sheet_that_is_not_an_image_stops(self) -> None:
        self.sheet.write_text("non è un'immagine")
        with self.assertRaises(SystemExit) as stop:
            self.cut()
        self.assertEqual(stop.exception.code, f"{self.sheet}: not an image")


if __name__ == "__main__":
    unittest.main()
