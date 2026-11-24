"""Cutting the presenter sheets: each figure by its outline, not by its cell."""

import shutil
import tempfile
import unittest
from pathlib import Path

from reelforge import outfit


@unittest.skipUnless(shutil.which("magick"), "needs ImageMagick 7")
class SplitTest(unittest.TestCase):
    def sheet(self, tmp: Path, figures: list[tuple[int, int, int, int]]) -> Path:
        """A white 300×200 sheet (100×100 cells) with a black rectangle per figure."""
        import numpy as np
        from PIL import Image

        pixels = np.full((200, 300, 3), 255, np.uint8)
        for left, top, right, bottom in figures:
            pixels[top:bottom, left:right] = 0
        path = tmp / "foglio.png"
        Image.fromarray(pixels).save(path)
        return path

    def test_a_hand_across_the_cell_line_stays_with_its_figure(self) -> None:
        import numpy as np
        from PIL import Image

        cells = [(20 + 100 * (n % 3), 20 + 100 * (n // 3)) for n in range(6)]
        figures = [(x, y, x + 50, y + 70) for x, y in cells]
        figures[0] = (20, 20, 115, 30)  # a hand reaching into the next cell
        figures.append((80, 140, 90, 150))  # a detached mark, in the fourth cell
        with tempfile.TemporaryDirectory() as tmp:
            tiles = Path(tmp) / "tiles"
            tiles.mkdir()
            outfit.split(self.sheet(Path(tmp), figures), tiles)
            first = np.array(Image.open(tiles / "0.png").convert("L"))
            second = np.array(Image.open(tiles / "1.png").convert("L"))
            fourth = np.array(Image.open(tiles / "3.png").convert("L"))
        # The whole hand in the first cutout, and none of it in the second.
        self.assertEqual((first < 128).sum(), 95 * 10)
        self.assertEqual((second < 128).sum(), 50 * 70)
        # The mark stays with the figure of its cell.
        self.assertEqual((fourth < 128).sum(), 50 * 70 + 10 * 10)

    def test_an_empty_cell_stops(self) -> None:
        figures = [(20 + 100 * (n % 3), 20, 70 + 100 * (n % 3), 90) for n in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            tiles = Path(tmp) / "tiles"
            tiles.mkdir()
            with self.assertRaises(SystemExit) as stop:
                outfit.split(self.sheet(Path(tmp), figures), tiles)
        self.assertIn("figure 4 is missing", str(stop.exception.code))
