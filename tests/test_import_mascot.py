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


FACES = ["blink", "happy", "neutral", "thinking"]
FX = ["coffee-ring", "confetti", "question", "sparkle-burst", "steam"]


def face_pixels(n: int):
    """A face, 60×60 (times the scale 0.5 of blink-fit.json, the 30×30 head on the pose)."""
    import numpy as np

    pixels = np.zeros((60, 60, 4), np.uint8)
    pixels[5:55, 5:55] = (*SKIN, 255)
    pixels[40:44, 20 + n : 40] = (*INK, 255)
    return pixels


def write_extras(folder: Path) -> None:
    """The rest of a Talking Explainer mascot: the faces (with the mouth faces), the effect
    stickers, the manifest, the review images and an original sheet."""
    import numpy as np

    for n, face in enumerate([*FACES, "mouth-open", "mouth-closed"]):
        write_png(folder / "faces" / f"{face}.png", face_pixels(n))
    for n, sticker in enumerate(FX):
        write_png(folder / "fx" / f"{sticker}.png", np.full((8, 8, 4), 40 * n, np.uint8))
    (folder / "manifest.json").write_text(json.dumps({"poses/explain": {"sheet": "poses.jpg"}}))
    for review in ("_review.png", "_mouth-review.png", "_blink-review.png"):
        write_png(folder / review, np.full((4, 4, 4), 200, np.uint8))
    (folder / "poses.jpg").write_bytes(b"the original pose sheet")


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

    def test_without_faces_the_head_is_the_pose_size_times_the_scale(self) -> None:
        write_mascot(self.mascot)
        # A change of the blink frame right of the head, off the pose: not an eyelid.
        closed = pose_pixels(blink=True)
        closed[18:21, 50:56] = (*INK, 255)
        write_png(self.mascot / "poses" / "explain-blink.png", closed)
        self.assertFalse((self.mascot / "faces").exists())
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        fit = self.fit("explain")
        # The pose (60×100) times the scale 0.5 of blink-fit.json, at its x, y.
        self.assertEqual(fit["head"], {"x": 15, "y": 10, "w": 30, "h": 50})
        eyelids = fit["eyelids"]
        self.assertLessEqual(eyelids["x"] + eyelids["w"], 45)

    def test_with_faces_the_head_is_the_face_size_times_the_scale(self) -> None:
        write_mascot(self.mascot)
        write_extras(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        # The faces are 60×60, times the scale 0.5.
        self.assertEqual(self.fit("explain")["head"], {"x": 15, "y": 10, "w": 30, "h": 30})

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

    def test_a_stop_midway_writes_nothing_and_a_rerun_imports(self) -> None:
        import numpy as np

        write_mascot(self.mascot)
        write_extras(self.mascot)
        # A blink frame of another size: the import stops at the eyelids of `explain`.
        write_png(self.mascot / "poses" / "explain-blink.png", np.zeros((10, 10, 4), np.uint8))
        code, out = self.run_command()
        self.assertEqual(code, 1)
        self.assertIn("not the size of its pose", out)
        self.assertFalse((self.tmp / "brand").exists())
        # With the presenter folder already there, it stays as it was: empty.
        self.presenter.mkdir(parents=True)
        code, out = self.run_command()
        self.assertEqual(code, 1)
        self.assertEqual(list(self.presenter.iterdir()), [])
        self.assertEqual([path.name for path in (self.tmp / "brand").iterdir()], ["presenter"])
        # Fixed, the same command imports: nothing of the stop is in the way.
        write_png(self.mascot / "poses" / "explain-blink.png", pose_pixels(blink=True))
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.outfit / "mouth-fit-explain.json").is_file())

    def test_a_forced_import_that_stops_keeps_the_earlier_one(self) -> None:
        import numpy as np

        write_mascot(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        before = {
            path.relative_to(self.presenter): path.read_bytes()
            for path in self.presenter.rglob("*")
            if path.is_file()
        }
        # A redrawn `explain` (copied before the stop) and a blink frame of another size.
        write_png(self.mascot / "poses" / "explain.png", pose_pixels(blink=True))
        write_png(self.mascot / "poses" / "explain-blink.png", np.zeros((10, 10, 4), np.uint8))
        code, out = self.run_command("--force")
        self.assertEqual(code, 1)
        after = {
            path.relative_to(self.presenter): path.read_bytes()
            for path in self.presenter.rglob("*")
            if path.is_file()
        }
        self.assertEqual(after, before)

    def test_a_forced_import_leaves_exactly_the_new_import(self) -> None:
        write_mascot(self.mascot)
        write_extras(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        (self.outfit / "stale.png").write_bytes(b"left by hand")
        # The new mascot: `explain` without its blink frame (plain), no faces, no review images.
        newer = self.tmp / "newer"
        write_mascot(newer)
        (newer / "poses" / "explain-blink.png").unlink()
        self.mascot = newer
        code, out = self.run_command("--force")
        self.assertEqual(code, 0, out)
        self.assertIn("plain: explain (no blink frame)", out)
        outfit = sorted(str(path.relative_to(self.outfit)) for path in self.outfit.rglob("*"))
        self.assertEqual(
            outfit, ["LICENSE-talking-explainer.txt", "explain.png", "point.png", "walk.png"]
        )
        sources = self.presenter / "base-source"
        kept = sorted(str(path.relative_to(sources)) for path in sources.rglob("*"))
        self.assertEqual(
            kept, ["LICENSE-talking-explainer.txt", "blink-fit.json", "mouth-fit.json", "poses"]
        )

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
        steps = self.status(out)
        self.assertEqual(steps["talking"]["status"], "done", steps["talking"])
        self.assertEqual(steps["base-outfit"]["status"], "done", steps["base-outfit"])

    def status(self, printed: str) -> dict:
        """The steps of the `init-presenter` status script with the printed values in brand.toml."""
        (self.tmp / "reelforge.toml").write_text('[folders]\nbrand = "brand"\n')
        snippet = printed[printed.index("\n[presenter]\n") :]
        snippet = snippet.replace(
            "[presenter]\n", '[presenter]\nfolder = "brand/presenter"\nbase_outfit = "base"\n', 1
        )
        (self.tmp / "brand" / "brand.toml").write_text(snippet)
        sys.path.insert(0, str(STATUS))
        self.addCleanup(sys.path.remove, str(STATUS))
        presenter_status = importlib.import_module("presenter_status")
        return {step["step"]: step for step in presenter_status.status(str(self.tmp))}

    def test_the_faces_become_expressions_of_the_outfit(self) -> None:
        write_mascot(self.mascot)
        write_extras(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        # One PNG per face, as it is, under its name; the mouth faces left out.
        for face in FACES:
            self.assertEqual(
                (self.outfit / f"{face}.png").read_bytes(),
                (self.mascot / "faces" / f"{face}.png").read_bytes(),
            )
        for mouth in ("mouth-open", "mouth-closed"):
            self.assertFalse((self.outfit / f"{mouth}.png").exists(), mouth)
        self.assertIn("expressions: blink, happy, neutral, thinking", out)
        values = tomllib.loads(out[out.index("\n[presenter]\n") :])
        self.assertEqual(values["presenter"]["expressions"], [FACES])
        # With the printed values written, the status of `init-presenter` moves past them.
        steps = self.status(out)
        self.assertEqual(steps["expressions"]["status"], "done", steps["expressions"])

    def test_the_effect_stickers_go_beside_the_presenter(self) -> None:
        write_mascot(self.mascot)
        write_extras(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        fx = self.tmp / "brand" / "fx"
        self.assertEqual(sorted(png.stem for png in fx.glob("*.png")), FX)
        for sticker in FX:
            self.assertEqual(
                (fx / f"{sticker}.png").read_bytes(),
                (self.mascot / "fx" / f"{sticker}.png").read_bytes(),
            )
            self.assertFalse((self.outfit / f"{sticker}.png").exists(), sticker)
        self.assertIn(f"fx: {', '.join(FX)} in {fx}", out)

    def test_the_sources_and_the_mit_notice_are_kept_beside_the_outfit(self) -> None:
        write_mascot(self.mascot)
        write_extras(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        sources = self.presenter / "base-source"
        # The original sheet, the manifest, the fit files, the review images and the blink
        # frames, as they are, under the names the fit files give.
        kept = [
            "poses.jpg",
            "manifest.json",
            "mouth-fit.json",
            "blink-fit.json",
            "_review.png",
            "_mouth-review.png",
            "_blink-review.png",
            "poses/explain-blink.png",
        ]
        for name in kept:
            self.assertEqual((sources / name).read_bytes(), (self.mascot / name).read_bytes(), name)
        # The `sheet` fields resolve from the fit file's own folder to the kept sources.
        fit = self.fit("explain")
        self.assertEqual(
            (self.outfit / fit["sheet"]).read_bytes(), (self.mascot / "mouth-fit.json").read_bytes()
        )
        self.assertEqual(
            (self.outfit / fit["eyelids"]["sheet"]).read_bytes(),
            (self.mascot / "poses" / "explain-blink.png").read_bytes(),
        )
        self.assertIn(f"sources: {sources}", out)

    def test_the_full_talking_explainer_notice_goes_with_every_imported_folder(self) -> None:
        write_mascot(self.mascot)
        write_extras(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        # The whole license text the Engine ships, with its exceptions (the demo artwork is not
        # MIT), beside the sources, in the outfit and with the effect stickers.
        engine = (ROOT / "docs" / "licenses" / "talking-explainer.txt").read_text()
        self.assertIn("Exceptions", engine)
        for folder in (self.presenter / "base-source", self.outfit, self.tmp / "brand" / "fx"):
            with self.subTest(folder.name):
                notice = (folder / "LICENSE-talking-explainer.txt").read_text()
                self.assertEqual(notice, engine)

    def test_a_mascot_without_faces_or_fx_still_imports_and_says_so(self) -> None:
        write_mascot(self.mascot)
        code, out = self.run_command()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.outfit / "mouth-fit-explain.json").is_file())
        self.assertIn("expressions: none (the mascot has no faces/)", out)
        self.assertIn("fx: none (the mascot has no fx/)", out)
        self.assertFalse((self.tmp / "brand" / "fx").exists())
        values = tomllib.loads(out[out.index("\n[presenter]\n") :])
        self.assertNotIn("expressions", values["presenter"])
        self.assertTrue(
            (self.presenter / "base-source" / "LICENSE-talking-explainer.txt").is_file()
        )


@unittest.skipUnless(EXTRA, "needs numpy and Pillow (the outfit extra)")
class HelpTest(unittest.TestCase):
    def test_the_help_lists_import_mascot(self) -> None:
        self.assertIn("\n    import-mascot <mascot folder> <outfit> [--force]", cli.USAGE)
        self.assertIn("import-mascot", cli.COMMANDS)


if __name__ == "__main__":
    unittest.main()
