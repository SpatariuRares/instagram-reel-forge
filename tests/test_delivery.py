"""`reelforge deliver`: an ordered folder of slides, the caption, one preview page and a ZIP,
checked against the template, with the render reused while nothing it depends on changed."""

import contextlib
import io
import json
import zipfile
from pathlib import Path
from unittest import mock

from reelforge import compose, delivery, renderer

from .examples import run_cli
from .test_handoff import FakeRenderer, HandoffProjectTest


def jpeg(width: int, height: int) -> bytes:
    """The header of a baseline JPEG of that size: SOI, a JFIF APP0 and the SOF0 frame."""
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof0 = (
        b"\xff\xc0\x00\x11\x08"
        + height.to_bytes(2)
        + width.to_bytes(2)
        + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    )
    return b"\xff\xd8" + app0 + sof0 + b"\xff\xd9"


class JpegRenderer(FakeRenderer):
    """Fake Renderer writing real JPEG headers of the template size, counting its captures."""

    size = (1080, 1350)
    captures: list[int] = []

    def slides(self, project: Path, plan: compose.CarouselPlan) -> list[Path]:
        type(self).captures.append(len(plan.slides))
        images = []
        for slide in plan.slides:
            image = project / f"shot-{slide.number}.jpg"
            image.write_bytes(jpeg(*self.size) + f"slide-{slide.number}".encode())
            images.append(image)
        return images


class DeliveryTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        self.write_config(formats=("reel", "carousel"))
        JpegRenderer.captures = []
        JpegRenderer.size = (1080, 1350)
        patch = mock.patch.dict(renderer.ADAPTERS, {"hyperframes": JpegRenderer})
        patch.start()
        self.addCleanup(patch.stop)
        self.post = self.write_explainer("skydive", slide_count=7, formats=["carousel"])
        (self.post / "logos").mkdir()
        (self.post / "logos/openai.com.png").write_bytes(b"logo one")
        self.out = self.root / "out/skydive"

    def deliver(self, *args: str) -> dict:
        with contextlib.redirect_stderr(io.StringIO()):
            raw, code = run_cli("deliver", "skydive", "--json", *args)
        self.assertEqual(code, 0, code)
        return json.loads(raw)

    def test_a_carousel_delivery_has_ordered_slides_caption_preview_and_zip(self):
        done = self.deliver()
        folder = self.out / "delivery"
        self.assertEqual(done["folder"], str(folder))
        self.assertTrue(done["ready"])
        self.assertFalse(done["reused"])
        self.assertEqual(done["rendered"], ["carousel", "caption"])
        self.assertEqual(done["slides"], [str(folder / f"slides/{n:02}.jpg") for n in range(1, 10)])
        for n, path in enumerate(done["slides"], 1):
            self.assertTrue(Path(path).is_absolute())
            self.assertEqual(Path(path).read_bytes(), (self.out / f"post-{n}.jpg").read_bytes())
        for key in ("caption", "preview", "zip"):
            self.assertTrue(Path(done[key]).is_absolute())
            self.assertTrue(Path(done[key]).is_file(), key)
        self.assertIsNone(done["reel"])
        self.assertFalse((self.out / "reel.mp4").exists())
        preview = Path(done["preview"]).read_text()
        self.assertEqual(preview.count("data:image/jpeg;base64,"), 9)
        self.assertIn("Details inside.", preview)
        with zipfile.ZipFile(done["zip"]) as bundle:
            self.assertEqual(
                bundle.namelist(),
                [*(f"slides/{n:02}.jpg" for n in range(1, 10)), "caption.txt", "preview.html"],
            )

    def test_the_text_output_shows_the_preview_and_the_zip(self):
        with contextlib.redirect_stderr(io.StringIO()):
            printed, code = run_cli("deliver", "skydive")
        self.assertEqual(code, 0, code)
        folder = self.out / "delivery"
        self.assertEqual(
            printed.splitlines(),
            [
                "skydive: delivery ready (rendered again: carousel, caption)",
                f"folder: {folder}",
                "slides: 9",
                f"preview: {folder / 'preview.html'}",
                f"zip: {folder / 'skydive.zip'}",
            ],
        )

    def test_an_unchanged_post_reuses_the_render(self):
        self.deliver()
        self.assertEqual(JpegRenderer.captures, [9])
        done = self.deliver()
        self.assertTrue(done["reused"])
        self.assertEqual(done["rendered"], [])
        self.assertEqual(JpegRenderer.captures, [9])
        self.assertTrue(Path(done["zip"]).is_file())

    def test_a_changed_logo_renders_the_post_again(self):
        self.deliver()
        (self.post / "logos/openai.com.png").write_bytes(b"logo two")
        done = self.deliver()
        self.assertEqual(done["rendered"], ["carousel", "caption"])
        self.assertEqual(JpegRenderer.captures, [9, 9])

    def test_a_changed_brand_asset_renders_the_post_again(self):
        self.deliver()
        (self.brand_dir / "tokens.css").write_text("/* changed */\n")
        self.assertEqual(self.deliver()["rendered"], ["carousel", "caption"])

    def test_a_deleted_slide_comes_back_from_the_slide_cache(self):
        self.deliver()
        before = (self.out / "post-3.jpg").read_bytes()
        (self.out / "post-3.jpg").unlink()
        done = self.deliver()
        self.assertEqual(done["rendered"], ["carousel"])
        self.assertEqual((self.out / "post-3.jpg").read_bytes(), before)
        self.assertEqual(JpegRenderer.captures, [9])

    def copy(self) -> dict:
        return json.loads((self.post / "copy.json").read_text())

    def write_copy(self, copy: dict) -> None:
        (self.post / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))

    def test_a_changed_slide_renders_that_slide_alone(self):
        self.deliver()
        others = {n: (self.out / f"post-{n}.jpg").read_bytes() for n in (1, 2, 5, 9)}
        copy = self.copy()
        copy["slides"][2]["text"] = "Another detail for testing."
        self.write_copy(copy)
        done = self.deliver()
        self.assertEqual(done["rendered"], ["carousel", "caption"])
        self.assertEqual(JpegRenderer.captures, [9, 1])
        for n, data in others.items():
            self.assertEqual((self.out / f"post-{n}.jpg").read_bytes(), data)
        self.assertEqual(len(list((self.out / "carousel/.slides").iterdir())), 9)

    def test_a_renderer_that_takes_fewer_slides_caches_none(self):
        self.deliver()
        copy = self.copy()
        copy["slides"][2]["text"] = "Another detail for testing."
        self.write_copy(copy)

        def none(self, project, plan):
            return []

        short = mock.patch.object(JpegRenderer, "slides", none)
        with short, contextlib.redirect_stderr(io.StringIO()):
            run_cli("deliver", "skydive")
        self.assertFalse((self.out / "carousel/.slides").exists())

    def test_a_changed_caption_renders_no_slide(self):
        self.deliver()
        copy = self.copy()
        copy["caption"] = "Another caption."
        self.write_copy(copy)
        self.deliver()
        self.assertEqual(JpegRenderer.captures, [9])

    def test_a_changed_hook_renders_every_slide(self):
        self.deliver()
        copy = self.copy()
        copy["hook"] = "A new cover? 📈"
        self.write_copy(copy)
        self.deliver()
        self.assertEqual(JpegRenderer.captures, [9, 9])

    def test_a_changed_engine_version_renders_again(self):
        self.deliver()
        with mock.patch.object(delivery, "engine_version", lambda: "99.0.0"):
            self.assertEqual(self.deliver()["rendered"], ["carousel", "caption"])

    def test_force_renders_everything_again(self):
        self.deliver()
        self.assertEqual(self.deliver("--force")["rendered"], ["carousel", "caption"])
        self.assertEqual(JpegRenderer.captures, [9, 9])

    def test_slides_of_the_wrong_size_are_not_a_ready_delivery(self):
        JpegRenderer.size = (1080, 1080)
        with contextlib.redirect_stderr(io.StringIO()):
            printed, code = run_cli("deliver", "skydive")
        self.assertEqual(printed, "")
        self.assertIsInstance(code, str)
        self.assertTrue(code.startswith("skydive: the delivery is not ready\n"), code)
        self.assertIn("carousel: slide 1 is 1080×1080, the template is 1080×1350", code)
        self.assertFalse((self.out / "delivery").exists())

    def test_jpeg_size_reads_the_frame_header(self):
        path = self.root / "x.jpg"
        path.write_bytes(jpeg(1080, 1350))
        self.assertEqual(delivery.jpeg_size(path), (1080, 1350))
        path.write_bytes(b"not a jpeg")
        self.assertIsNone(delivery.jpeg_size(path))

    def test_a_reel_only_post_delivers_its_reel_and_caption(self):
        self.write_explainer("reel-only", slide_count=2, formats=["reel"])
        with contextlib.redirect_stderr(io.StringIO()):
            raw, code = run_cli("deliver", "reel-only", "--json")
        self.assertEqual(code, 0, code)
        done = json.loads(raw)
        self.assertEqual(done["slides"], [])
        self.assertTrue(Path(done["reel"]).is_file())
        with zipfile.ZipFile(done["zip"]) as bundle:
            self.assertEqual(bundle.namelist(), ["reel.mp4", "caption.txt", "preview.html"])

    def test_wrong_options_print_the_usage(self):
        from reelforge import cli as engine

        printed, code = run_cli("deliver", "skydive", "--bogus")
        self.assertEqual((printed, code), ("", engine.USAGE))
