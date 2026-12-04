"""The eyelid fit: the eyelid patch of a talking pose cut from its eyelid sheet, written into the
fit file of the pose next to its mouths."""

import contextlib
import dataclasses
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import brand, cli, eyelids, hyperframes, mouths, presenter
from reelforge.brand import Presenter
from reelforge.compose import Sources
from reelforge.paths import CONTENT, OUT

from .test_mouths import INK, SKIN, draw_head, write_pose, write_sheet

EXTRA = importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL")


def write_eyelid_sheet(path: Path, empty: bool = False) -> None:
    """A white 2×1 sheet of 200-pixel cells: the neutral head, then the same head with its eyes
    closed (two lines in place of the eyes), unless `empty`."""
    import numpy as np
    from PIL import Image

    pixels = np.full((200, 400, 3), 255, np.uint8)
    draw_head(pixels, 25, 25, 150, "neutral")
    if not empty:
        draw_head(pixels, 227, 23, 150, "neutral")
        rows, cols = np.indices(pixels.shape[:2])
        y, x = (rows - 23) / 150, (cols - 227) / 150
        for cx in (0.35, 0.65):
            eye = (y - 0.42) ** 2 + (x - cx) ** 2 < 0.07**2
            pixels[eye] = SKIN
            pixels[eye & (abs(y - 0.44) < 0.012)] = INK
    Image.fromarray(pixels).save(path)


@unittest.skipUnless(EXTRA, "needs numpy and Pillow (the outfit extra)")
class EyelidsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.outfit = self.tmp / "presentatrice/base"
        self.outfit.mkdir(parents=True)
        write_pose(self.outfit / "spiega.png")
        self.sheet = self.tmp / "palpebre.png"
        pack = brand.Brand(self.tmp, "Lanterna", self.tmp, self.tmp, (), None)
        presenter = Presenter(self.tmp / "presentatrice", "base", ("ciao", "spiega"), (), {})
        pack = dataclasses.replace(pack, presenter=presenter)
        self.enterContext(mock.patch.object(brand, "current", lambda: pack))

    def cut(self, pose: str = "spiega") -> dict:
        with mock.patch("builtins.print"):
            eyelids.eyelids(self.sheet, "base", pose)
        return json.loads((self.outfit / f"mouth-fit-{pose}.json").read_text())

    def test_the_eyelid_patch_goes_over_the_eyes_of_the_pose(self) -> None:
        from PIL import Image

        write_eyelid_sheet(self.sheet)
        patch = self.cut()["eyelids"]
        self.assertEqual(patch["file"], "eyelids/spiega.png")
        image = Image.open(self.outfit / patch["file"])
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.size, (patch["w"], patch["h"]))
        # The head of the pose is half the one of the sheet, at (90, 40): its eyes are centred at
        # (127.5, 71.5), 0.3 of the head apart.
        self.assertAlmostEqual(patch["scale"], 0.5, delta=0.03)
        self.assertAlmostEqual(patch["x"] + patch["w"] / 2, 127.5, delta=3)
        self.assertAlmostEqual(patch["y"] + patch["h"] / 2, 71.5, delta=3)
        self.assertTrue(75 * 0.42 <= patch["w"] <= 75 * 0.9, patch)
        # Above the mouth, which stays the pose's.
        self.assertLess(patch["y"] + patch["h"], 40 + 0.71 * 75)

    def test_the_sheet_stays_in_the_outfit_folder_and_the_mouths_stay_in_the_fit(self) -> None:
        write_sheet(self.tmp / "bocche.png")
        with mock.patch("builtins.print"):
            mouths.mouths(self.tmp / "bocche.png", "base", "spiega")
        cut_mouths = json.loads((self.outfit / "mouth-fit-spiega.json").read_text())
        write_eyelid_sheet(self.sheet)
        fit = self.cut()
        self.assertEqual(fit["mouths"], cut_mouths["mouths"])
        self.assertEqual(fit["eyelids"]["sheet"], "eyelid-sheet-spiega.png")
        kept = self.outfit / "eyelid-sheet-spiega.png"
        self.assertEqual(kept.read_bytes(), self.sheet.read_bytes())
        # Cutting the mouths again keeps the eyelids.
        with mock.patch("builtins.print"):
            mouths.mouths(self.tmp / "bocche.png", "base", "spiega")
        again = json.loads((self.outfit / "mouth-fit-spiega.json").read_text())
        self.assertEqual(again["eyelids"], fit["eyelids"])
        # Cutting the eyelids again from the kept sheet gives the same fit.
        self.sheet = kept
        self.assertEqual(self.cut(), again)

    def test_an_unknown_pose_stops(self) -> None:
        write_eyelid_sheet(self.sheet)
        with self.assertRaises(SystemExit) as stop:
            self.cut("vola")
        self.assertEqual(
            stop.exception.code, "the brand pack has no pose «vola» (presenter.poses of brand.toml)"
        )

    def test_a_sheet_without_the_closed_eyes_stops_naming_the_layout(self) -> None:
        write_eyelid_sheet(self.sheet, empty=True)
        with self.assertRaises(SystemExit) as stop:
            self.cut()
        message = str(stop.exception.code)
        self.assertIn("cell 2 (blink) is empty", message)
        self.assertIn("2×1", message)
        self.assertNotIn("\n", message)
        self.assertFalse((self.outfit / "mouth-fit-spiega.json").exists())


class CommandTest(unittest.TestCase):
    def test_eyelids_cuts_the_eyelid_sheet_of_a_pose(self) -> None:
        with (
            mock.patch.object(eyelids, "eyelids") as cut,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertTrue(cli.run(["eyelids", "palpebre.png", "base", "spiega"], CONTENT, OUT))
        cut.assert_called_once_with(Path("palpebre.png"), "base", "spiega")

    def test_the_help_of_eyelids_is_the_command_list(self) -> None:
        self.assertIn("\n    eyelids <sheet> <outfit> <pose>", cli.USAGE)
        self.assertIn("eyelids", cli.COMMANDS)

    def test_eyelid_sheets_stay_in_the_outfit_and_the_eyelid_patches_are_copied(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outfits, project = Path(tmp) / "presentatrice", Path(tmp) / "progetto"
            base = outfits / "base"
            (base / "eyelids").mkdir(parents=True)
            for name in ("ciao.png", "eyelid-sheet-ciao.png", "eyelids/ciao.png"):
                (base / name).write_text(name)
            outfit = Presenter(outfits, "base", ("ciao",), (), {})
            wardrobe = presenter.wardrobe(outfit, "base", ("ciao",))
            hyperframes.staged_sources(project, {}, Sources(presenter=wardrobe))
            copied = sorted(
                str(path.relative_to(project / "assets/presenter"))
                for path in (project / "assets/presenter").rglob("*.*")
            )
            self.assertEqual(copied, ["ciao.png", "eyelids/ciao.png"])


if __name__ == "__main__":
    unittest.main()
