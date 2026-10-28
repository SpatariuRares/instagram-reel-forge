"""Il taglio dei fogli della presentatrice: ogni figura dal suo contorno, non dalla cella."""

import shutil
import tempfile
import unittest
from pathlib import Path

from auxio_social import outfit


@unittest.skipUnless(shutil.which("magick"), "serve ImageMagick 7")
class SplitTest(unittest.TestCase):
    def sheet(self, tmp: Path, figures: list[tuple[int, int, int, int]]) -> Path:
        """Un foglio bianco 300×200 (celle 100×100) con un rettangolo nero per figura."""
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
        figures[0] = (20, 20, 115, 30)  # una mano che passa nella cella accanto
        figures.append((80, 140, 90, 150))  # un segno staccato, nella quarta cella
        with tempfile.TemporaryDirectory() as tmp:
            tiles = Path(tmp) / "tiles"
            tiles.mkdir()
            outfit.split(self.sheet(Path(tmp), figures), tiles)
            first = np.array(Image.open(tiles / "0.png").convert("L"))
            second = np.array(Image.open(tiles / "1.png").convert("L"))
            fourth = np.array(Image.open(tiles / "3.png").convert("L"))
        # La mano intera nel primo ritaglio, e niente di lei nel secondo.
        self.assertEqual((first < 128).sum(), 95 * 10)
        self.assertEqual((second < 128).sum(), 50 * 70)
        # Il segno resta con la figura della sua cella.
        self.assertEqual((fourth < 128).sum(), 50 * 70 + 10 * 10)

    def test_an_empty_cell_stops(self) -> None:
        figures = [(20 + 100 * (n % 3), 20, 70 + 100 * (n % 3), 90) for n in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            tiles = Path(tmp) / "tiles"
            tiles.mkdir()
            with self.assertRaises(SystemExit) as stop:
                outfit.split(self.sheet(Path(tmp), figures), tiles)
        self.assertIn("la figura 4 manca", str(stop.exception.code))
