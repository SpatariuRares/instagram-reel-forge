"""The mascot import: a Talking Explainer mascot folder (poses, their blink frames, six mouth
patches per pose and the fit files) turned into an outfit of the presenter, through the command
`reelforge import-mascot <mascot folder> <outfit>`.

The tests build a tiny synthetic mascot in a temporary folder (no real avatar) and read only what
the command writes, prints and the exit code."""

import contextlib
import dataclasses
import importlib
import importlib.util
import io
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from reelforge import brand, cli
from reelforge.brand import Presenter
from reelforge.paths import CONTENT, OUT

EXTRA = importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL")
ROOT = Path(__file__).resolve().parent.parent
STATUS = ROOT / "skills" / "init-presenter" / "scripts"
VISEMES = ["closed", "small", "open", "wide", "round", "fv"]
SKIN, HAIR, INK, BODY = (236, 196, 168), (90, 50, 30), (30, 20, 20), (60, 90, 160)
# The pose: 60×100, a head (skin) at (15, 10) of 30×30, eyes at y 16-21, the mouth window at
# (24, 30) of 12×6; a body below.
WIDTH, HEIGHT = 60, 100
EYES = ((20, 16, 25, 21), (35, 16, 40, 21))
MOUTH = {"x": 24, "y": 30, "w": 12, "h": 6}


def write_png(path: Path, pixels) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels, "RGBA").save(path)


def pose_pixels(blink: bool = False):
    """The pose, eyes open, or with the eyes closed (skin with a dark line) for its blink frame."""
    import numpy as np

    pixels = np.zeros((HEIGHT, WIDTH, 4), np.uint8)
    pixels[10:40, 15:45] = (*SKIN, 255)
    pixels[10:15, 15:45] = (*HAIR, 255)
    pixels[40:95, 18:42] = (*BODY, 255)
    for left, top, right, bottom in EYES:
        if blink:
            pixels[bottom - 1 : bottom, left:right] = (*INK, 255)
        else:
            pixels[top:bottom, left:right] = (*INK, 255)
    return pixels


def mouth_patch(n: int):
    """A mouth patch at the size of the mouth window, a different red per viseme."""
    import numpy as np

    pixels = np.zeros((MOUTH["h"], MOUTH["w"], 4), np.uint8)
    pixels[1:-1, 2:-2] = (120 + 20 * n, 30, 40, 255)
    return pixels


def write_mascot(folder: Path, low: bool = False) -> None:
    """A Talking Explainer mascot: `explain` talks and blinks, `point` has mouths but no blink
    frame, `walk` has neither (plain); with `low`, `sit` talks and blinks with a fit score under
    the floor."""
    talking = ["explain", "point"] + (["sit"] if low else [])
    for pose in ["walk", *talking]:
        write_png(folder / "poses" / f"{pose}.png", pose_pixels())
    for pose in ["explain"] + (["sit"] if low else []):
        write_png(folder / "poses" / f"{pose}-blink.png", pose_pixels(blink=True))
    for pose in talking:
        for n, viseme in enumerate(VISEMES):
            write_png(folder / "mouths" / pose / f"{viseme}.png", mouth_patch(n))
    mouth_fit = {pose: {**MOUTH, "score": 0.3 if pose == "sit" else 0.9} for pose in talking}
    blink_fit = {
        "explain": {"score": 0.9, "scale": 0.5, "x": 15, "y": 10, "blink": True},
        "point": {"score": 0.9, "scale": 0.5, "x": 15, "y": 10, "blink": False},
        "walk": {"score": 0.65, "scale": 0.2, "x": 15, "y": 10, "blink": False},
    }
    if low:
        blink_fit["sit"] = {"score": 0.3, "scale": 0.5, "x": 15, "y": 10, "blink": True}
    (folder / "mouth-fit.json").write_text(json.dumps(mouth_fit))
    (folder / "blink-fit.json").write_text(json.dumps(blink_fit))


@unittest.skipUnless(EXTRA, "needs numpy and Pillow (the outfit extra)")
class ImportMascotTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.mascot = self.tmp / "mascot-talking"
        self.presenter = self.tmp / "brand" / "presenter"
        self.outfit = self.presenter / "base"
        pack = brand.Brand(self.tmp, "Lanterna", self.tmp, self.tmp, (), None)
        presenter = Presenter(self.presenter, "base", ("hello",), (), {})
        pack = dataclasses.replace(pack, presenter=presenter)
        self.enterContext(mock.patch.object(brand, "current", lambda: pack))

    def run_command(self, *extra: str, outfit: str = "base") -> tuple[int, str]:
        """Runs the command line; its exit code and what it printed (stdout and the message of a
        stop)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                handled = cli.run(["import-mascot", str(self.mascot), outfit, *extra], CONTENT, OUT)
            except SystemExit as stop:
                return (0 if stop.code is None else 1), out.getvalue() + str(stop.code or "")
        self.assertTrue(handled)
        return 0, out.getvalue()

    def fit(self, pose: str) -> dict:
        return json.loads((self.outfit / f"mouth-fit-{pose}.json").read_text())

    def test_the_mascot_becomes_an_outfit_with_its_talking_poses(self) -> None:
        from PIL import Image

        write_mascot(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        # Every pose PNG, as it is, under its pose name; no blink frame among the poses.
        for pose in ("explain", "point", "walk"):
            self.assertEqual(
                (self.outfit / f"{pose}.png").read_bytes(),
                (self.mascot / "poses" / f"{pose}.png").read_bytes(),
            )
        self.assertFalse((self.outfit / "explain-blink.png").exists())
        # The talking and blinking pose: its six mouths, reused as they are, at the source window.
        fit = self.fit("explain")
        self.assertEqual(fit["pose"], "explain")
        self.assertEqual(fit["match"], 0.9)
        self.assertEqual(fit["scale"], 0.5)
        self.assertEqual(list(fit["mouths"]), VISEMES)
        for viseme in VISEMES:
            with self.subTest(viseme):
                box = fit["mouths"][viseme]
                self.assertEqual(
                    box, {"file": f"mouths/explain/{viseme}.png", "x": 24, "y": 30, "w": 12, "h": 6}
                )
                self.assertEqual(
                    (self.outfit / box["file"]).read_bytes(),
                    (self.mascot / "mouths" / "explain" / f"{viseme}.png").read_bytes(),
                )
        # Its eyelids: the closed eyes of the blink frame, over the eyes and above the mouth.
        eyelids = fit["eyelids"]
        self.assertEqual(eyelids["file"], "eyelids/explain.png")
        with Image.open(self.outfit / eyelids["file"]) as file:
            image = file.convert("RGBA")
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.size, (eyelids["w"], eyelids["h"]))
        self.assertLessEqual(eyelids["x"], 20)
        self.assertGreaterEqual(eyelids["x"] + eyelids["w"], 40)
        self.assertLessEqual(eyelids["y"], 16)
        self.assertGreaterEqual(eyelids["y"] + eyelids["h"], 21)
        self.assertLessEqual(eyelids["y"] + eyelids["h"], MOUTH["y"])
        # The patch shows the closed eye (skin where the open eye was) in its middle.
        pixel = image.getpixel((22 - eyelids["x"], 18 - eyelids["y"]))
        self.assertEqual(pixel[:3], SKIN)
        self.assertGreater(pixel[3], 200)
        # The poses without a blink frame or without mouths stay plain: no fit file, no patches.
        for pose in ("point", "walk"):
            self.assertFalse((self.outfit / f"mouth-fit-{pose}.json").exists(), pose)
            self.assertFalse((self.outfit / "mouths" / pose).exists(), pose)
        self.assertFalse((self.outfit / "eyelids" / "point.png").exists())
        # The summary: what talks and blinks, what stayed plain and why, the values to paste.
        self.assertIn("talking: explain (mouths and eyelids)", out)
        self.assertIn("plain: point (no blink frame)", out)
        self.assertIn("plain: walk (no mouths)", out)
        snippet = out[out.index("\n[presenter]\n") :]
        values = tomllib.loads(snippet)
        self.assertEqual(values["presenter"]["poses"], ["explain", "point", "walk"])
        self.assertEqual(values["presenter"]["talking"], {"base": ["explain"]})

    def test_a_mouth_patch_the_size_of_the_pose_is_cut_to_its_box(self) -> None:
        import numpy as np
        from PIL import Image

        write_mascot(self.mascot)
        full = np.zeros((HEIGHT, WIDTH, 4), np.uint8)
        full[31:35, 26:34] = (200, 30, 40, 255)
        write_png(self.mascot / "mouths" / "explain" / "open.png", full)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        box = self.fit("explain")["mouths"]["open"]
        self.assertEqual(box, {"file": "mouths/explain/open.png", "x": 26, "y": 31, "w": 8, "h": 4})
        with Image.open(self.outfit / box["file"]) as image:
            self.assertEqual(image.size, (8, 4))

    def test_an_existing_outfit_stops_the_import_unless_forced(self) -> None:
        write_mascot(self.mascot)
        self.outfit.mkdir(parents=True)
        (self.outfit / "explain.png").write_text("approved")
        code, out = self.run_command()
        self.assertEqual(code, 1)
        self.assertEqual(
            out, f"outfit «base» already exists ({self.outfit}): add --force to import over it"
        )
        self.assertEqual((self.outfit / "explain.png").read_text(), "approved")
        code, out = self.run_command("--force")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.outfit / "mouth-fit-explain.json").is_file())

    def test_a_missing_source_file_stops_with_one_line_naming_it(self) -> None:
        cases = {
            "pose PNG": (
                lambda: (self.mascot / "poses" / "point.png").unlink(),
                "no pose PNG poses/point.png",
            ),
            "mouth patch": (
                lambda: (self.mascot / "mouths" / "explain" / "wide.png").unlink(),
                "no mouth patch mouths/explain/wide.png",
            ),
            "mouth fit entry": (
                lambda: self.drop_entry("mouth-fit.json", "point"),
                "mouth-fit.json has no entry for point",
            ),
            "blink fit entry": (
                lambda: self.drop_entry("blink-fit.json", "explain"),
                "blink-fit.json has no entry for explain",
            ),
        }
        for name, (remove, message) in cases.items():
            with self.subTest(name):
                write_mascot(self.mascot)
                remove()
                code, out = self.run_command(outfit=name.replace(" ", "-"))
                self.assertEqual(code, 1)
                self.assertEqual(out, f"{self.mascot}: {message}")
                self.assertFalse((self.presenter / name.replace(" ", "-")).exists())

    def drop_entry(self, file: str, pose: str) -> None:
        table = json.loads((self.mascot / file).read_text())
        del table[pose]
        (self.mascot / file).write_text(json.dumps(table))

    def test_a_pose_with_a_low_fit_score_is_reported_and_imported_plain(self) -> None:
        write_mascot(self.mascot, low=True)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        self.assertIn("plain: sit (fit score 0.3 under 0.5)", out)
        self.assertTrue((self.outfit / "sit.png").is_file())
        self.assertFalse((self.outfit / "mouth-fit-sit.json").exists())
        values = tomllib.loads(out[out.index("\n[presenter]\n") :])
        self.assertIn("sit", values["presenter"]["poses"])
        self.assertEqual(values["presenter"]["talking"], {"base": ["explain"]})

    def test_with_the_printed_values_the_status_reports_talking_done(self) -> None:
        write_mascot(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        (self.tmp / "reelforge.toml").write_text('[folders]\nbrand = "brand"\n')
        printed = out[out.index("\n[presenter]\n") :]
        printed = printed.replace(
            "[presenter]\n", '[presenter]\nfolder = "brand/presenter"\nbase_outfit = "base"\n', 1
        )
        (self.tmp / "brand" / "brand.toml").write_text(printed)
        sys.path.insert(0, str(STATUS))
        self.addCleanup(sys.path.remove, str(STATUS))
        presenter_status = importlib.import_module("presenter_status")
        steps = {step["step"]: step for step in presenter_status.status(str(self.tmp))}
        self.assertEqual(steps["talking"]["status"], "done", steps["talking"])
        self.assertEqual(steps["base-outfit"]["status"], "done", steps["base-outfit"])


@unittest.skipUnless(EXTRA, "needs numpy and Pillow (the outfit extra)")
class HelpTest(unittest.TestCase):
    def test_the_help_lists_import_mascot(self) -> None:
        self.assertIn("\n    import-mascot <mascot folder> <outfit> [--force]", cli.USAGE)
        self.assertIn("import-mascot", cli.COMMANDS)


if __name__ == "__main__":
    unittest.main()
