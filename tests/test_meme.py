"""The engine's meme model («meme»): a setup and its punchline on one image, composed from
copy.json (`"format": "meme"`) and handed to the Renderer as a Scene Plan, like the explainer."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from reelforge import compose, content, models

ROOT = Path(__file__).resolve().parent.parent

# A meme: the setup on the line above the picture, the punchline (the hook) in its lettering.
COPY = {
    "format": "meme",
    "name": "Il lunedì",
    "setup": "Lunedì mattina",
    "hook": "Ci penso martedì. 😂",
    "image": "meme.png",
    "caption": "Ci penso martedì. 😂\n\nTagga chi lo dice ogni settimana.",
}


def write_meme(folder: Path, copy: dict) -> None:
    """copy.json of the meme `lunedi` in `folder`, with its picture next to it."""
    saved = folder / "lunedi"
    saved.mkdir()
    (saved / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
    (saved / "meme.png").write_bytes(b"\x89PNG")


class MemeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def composed(self, copy: dict) -> dict:
        write_meme(self.folder, copy)
        return content.composed("lunedi", self.folder)

    def test_a_meme_post_goes_through_the_meme_model(self) -> None:
        self.assertEqual(models.model_of(COPY).name, "meme")
        post = self.composed(COPY)
        self.assertEqual(post["hook_text"], "Ci penso martedì.")
        self.assertEqual(post["images"], [self.folder / "lunedi/meme.png"])

    def test_the_carousel_is_one_image_with_the_setup_above_the_picture(self) -> None:
        post = self.composed(COPY)
        plan = compose.carousel_plan(models.model_of(post).carousel(post))
        [slide] = plan.slides
        self.assertEqual((slide.block, slide.number, plan.total), ("image", 1, 1))
        self.assertEqual(
            (slide.slide["image"], slide.slide["title"]), ("meme.png", "Lunedì mattina")
        )

    def test_the_reel_shows_the_image_then_the_closing_of_the_brand_pack(self) -> None:
        post = self.composed(COPY)
        plan = compose.reel_plan(post, models.model_of(post).reel(post))
        # The image for the time to look at it (4 s), the closing of the test brand pack (3 s).
        self.assertEqual([scene.block for scene in plan.scenes], ["image", "closing"])
        self.assertEqual([scene.start for scene in plan.scenes], [0, 4])
        self.assertEqual(plan.seconds, 7)
        self.assertEqual(plan.scenes[0].slide["title"], "Lunedì mattina")

    def test_a_meme_without_its_fields_stops_naming_them(self) -> None:
        copy = {key: value for key, value in COPY.items() if key not in ("setup", "image")}
        with self.assertRaises(SystemExit) as stop:
            self.composed(copy)
        self.assertEqual(stop.exception.code, "copy.json of lunedi without setup, image")

    def test_a_setup_that_does_not_fit_the_line_above_the_picture_stops(self) -> None:
        copy = COPY | {"setup": "Il lunedì mattina alle sette e mezza"}
        with self.assertRaises(SystemExit) as stop:
            self.composed(copy)
        self.assertEqual(
            stop.exception.code,
            "the slides of Il lunedì do not work:\n"
            "the image: «setup» over 5 words\n"
            "the image: «setup» over 20 characters, it does not fit a line",
        )

    def test_a_meme_without_its_picture_next_to_copy_stops(self) -> None:
        write_meme(self.folder, COPY)
        (self.folder / "lunedi/meme.png").unlink()
        with self.assertRaises(SystemExit) as stop:
            content.composed("lunedi", self.folder)
        self.assertIn(f"meme.png is not in {self.folder / 'lunedi'}", stop.exception.code)


class FreshInterpreterTest(unittest.TestCase):
    def test_the_meme_module_imports_and_composes_on_its_own(self) -> None:
        # In a fresh interpreter the meme module is the first import, with its own rules:
        # no hidden import order, and importing it does not reach the shared content module.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_meme(folder, COPY)
            code = (
                "import json, sys\n"
                "from pathlib import Path\n"
                "from reelforge.models.meme import FIELDS, MODEL, problems\n"
                f"folder = Path({str(folder)!r})\n"
                "copy = json.loads((folder / 'lunedi/copy.json').read_text())\n"
                "print('reelforge.content' in sys.modules)\n"
                "post = MODEL.compose('lunedi', folder / 'lunedi', copy)\n"
                "print(post['hook_text'])\n"
            )
            done = subprocess.run(
                [sys.executable, "-P", "-c", code],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), ["False", "Ci penso martedì."])


if __name__ == "__main__":
    unittest.main()
