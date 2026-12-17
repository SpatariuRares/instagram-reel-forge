"""An animated slide of the carousel: an `image` slide whose file is a GIF or an MP4. `check`
accepts it, the fill shows its first frame in the stills and writes the slide's own page with the
image as a looping video, `render` makes that slide post-N.mp4, and Handoff and delivery carry it
in its place among the JPEG slides."""

import json
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelforge import blocks, compose, content, delivery, handoff, hyperframes, media_probe, render

from .test_handoff import FakeRenderer
from .test_meme import COPY

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def animated(target: Path, seconds: float = 2.5, size: str = "320x240") -> None:
    """A real animated file (GIF or MP4, by its suffix) of `seconds` at 8 frames per second."""
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
         f"testsrc=size={size}:rate=8", "-t", f"{seconds}", "-pix_fmt", "yuv420p"
         if target.suffix == ".mp4" else "rgb8", str(target)],
        check=True,
    )  # fmt: skip


def meme(folder: Path, image: str) -> None:
    """The meme `lunedi` in `folder` with its picture `image` next to copy.json."""
    saved = folder / "lunedi"
    saved.mkdir(exist_ok=True)
    (saved / "copy.json").write_text(json.dumps(COPY | {"image": image}, ensure_ascii=False))
    if Path(image).suffix in (".gif", ".mp4"):
        animated(saved / image)
    else:
        (saved / image).write_bytes(b"\x89PNG")


class LoopSecondsTest(unittest.TestCase):
    def test_a_short_image_plays_whole_loops_up_to_six_seconds_and_a_long_one_is_cut(self):
        self.assertEqual(media_probe.loop_seconds(4.5), 9.0)
        self.assertEqual(media_probe.loop_seconds(2.0), 6.0)
        self.assertEqual(media_probe.loop_seconds(6.0), 6.0)
        self.assertEqual(media_probe.loop_seconds(20.0), 15.0)


@unittest.skipUnless(FFMPEG, "needs ffmpeg and ffprobe")
class AnimatedMemeTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_a_gif_or_an_mp4_is_a_valid_image_and_another_video_is_not(self) -> None:
        for image in ("meme.gif", "meme.mp4"):
            with self.subTest(image):
                meme(self.folder, image)
                images = content.composed("lunedi", self.folder)["images"]
                self.assertEqual([path.name for path in images], [image])
        (self.folder / "lunedi/meme.mov").write_bytes(b"mov")
        copy = COPY | {"image": "meme.mov"}
        (self.folder / "lunedi/copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        with self.assertRaises(SystemExit) as stop:
            content.composed("lunedi", self.folder)
        self.assertIn("«image» is a PNG, a JPEG, a WebP, a GIF or an MP4", str(stop.exception.code))

    def test_the_fill_shows_the_first_frame_and_writes_the_slide_as_a_looping_video(self) -> None:
        meme(self.folder, "meme.gif")
        out = self.folder / "out"
        render.prepare("lunedi", self.folder, out, formats=[render.CAROUSEL])
        project = out / "lunedi/carousel"
        illustrations = project / "assets/illustrations"
        self.assertTrue((illustrations / "meme.gif.poster.png").is_file())
        self.assertAlmostEqual(media_probe.duration(illustrations / "meme.gif.loop.mp4"), 7.5, 1)
        index = (project / "index.html").read_text()
        self.assertIn('src="assets/illustrations/meme.gif.poster.png"', index)
        self.assertNotIn("<video", index)
        animated = project / "animated/1"
        self.assertTrue((animated / "package.json").is_file())
        self.assertTrue((animated / "assets/illustrations/meme.gif.loop.mp4").is_file())
        page = (animated / "index.html").read_text()
        self.assertIn('<video data-hf-id="hf-m3kb" class="picture" id="animated-image"', page)
        self.assertIn('src="assets/illustrations/meme.gif.loop.mp4" muted playsinline', page)
        self.assertIn('data-start="0" data-duration="7.5"></video>', page)
        self.assertIn("Lunedì mattina", page)
        self.assertNotIn("meme.gif.poster.png", page)

        # Back to a still picture: the page of the animated slide of the previous fill goes.
        (self.folder / "lunedi/meme.png").write_bytes(b"\x89PNG")
        copy = COPY | {"image": "meme.png"}
        (self.folder / "lunedi/copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        render.prepare("lunedi", self.folder, out, formats=[render.CAROUSEL])
        self.assertFalse((project / "animated").exists())
        self.assertIn('src="assets/illustrations/meme.png"', (project / "index.html").read_text())

    def test_a_brand_block_built_on_image_under_another_name_is_animated_too(self) -> None:
        # A brand pack block «meme», the engine «image» with its own name and rules.
        meme(self.folder, "meme.gif")
        out = self.folder / "out"
        render.prepare("lunedi", self.folder, out, formats=[render.CAROUSEL])
        project = out / "lunedi/carousel"
        catalog = dict(blocks.CATALOG)
        catalog["meme"] = replace(catalog["image"], name="meme")
        slide = {"kind": "meme", "image": "meme.gif", "title": "Lunedì mattina"}
        plan = compose.CarouselPlan(slides=(compose.CarouselSlide(slide, "meme", 1, 0),))
        with mock.patch.object(hyperframes, "CATALOG", catalog):
            hyperframes.write_carousel(project, COPY, plan)
        page = (project / "animated/1/index.html").read_text()
        self.assertIn('src="assets/illustrations/meme.gif.loop.mp4" muted playsinline', page)

    def test_delivery_checks_the_size_of_an_mp4_slide_and_packs_it_in_its_place(self) -> None:
        out = self.folder / "out"
        out.mkdir()
        (out / "post-1.jpg").write_bytes(b"jpeg")
        animated(out / "post-2.mp4", seconds=1, size="1080x1350")
        (out / "caption.txt").write_text("caption\n")
        with mock.patch.object(delivery, "jpeg_size", lambda path: (1080, 1350)):
            self.assertEqual(delivery.slide_problems(out, 2), [])
            with mock.patch.object(delivery, "template_size", lambda folder: (1080, 1080)):
                problems = delivery.slide_problems(out, 2)
        self.assertEqual(len(problems), 2)
        self.assertIn("slide 2 is 1080×1350, the template is 1080×1080", problems[1])
        _, _, files = delivery._pack("lunedi", out, ("carousel",), 2, ())
        self.assertEqual([Path(path).name for path in files["slides"]], ["01.jpg", "02.mp4"])
        preview = Path(files["preview"]).read_text()
        # A broken video is reported, not a traceback.
        (out / "post-2.mp4").write_bytes(b"garbage")
        with mock.patch.object(delivery, "jpeg_size", lambda path: (1080, 1350)):
            self.assertEqual(
                delivery.slide_problems(out, 2),
                [f"carousel: slide 2 is not an MP4 video ({(out / 'post-2.mp4').resolve()})"],
            )
        self.assertIn('<video controls loop muted playsinline src="slides/02.mp4">', preview)


class AnimatedRenderTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_the_slide_with_its_own_page_is_rendered_as_an_mp4_in_its_place(self) -> None:
        project = self.folder / "carousel"
        project.mkdir()
        (project / "animated/2").mkdir(parents=True)
        (project / "animated/2/index.html").write_text("<html></html>")
        stills = [project / f"frame-{n}.jpg" for n in (1, 2, 3)]
        plan = compose.CarouselPlan(
            slides=tuple(
                compose.CarouselSlide({"kind": "point"}, "point", n, n - 1) for n in (1, 2, 3)
            )
        )
        runs = []
        with (
            mock.patch.object(hyperframes, "capture_stills", lambda *args: list(stills)),
            mock.patch.object(hyperframes, "hyperframes", lambda *args: runs.append(args)),
        ):
            images = hyperframes.HyperFrames().slides(project, plan)
        video = (project / ".hyperframes/slides/slide-2.mp4").resolve()
        self.assertEqual(images, [stills[0], video, stills[2]])
        self.assertEqual(runs, [(project / "animated/2", "render", "--output", str(video))])

    def test_an_mp4_slide_becomes_post_n_mp4_and_replaces_the_previous_slides(self) -> None:
        class VideoRenderer(FakeRenderer):
            def slides(self, project, plan):
                project.mkdir(parents=True, exist_ok=True)
                (project / "a.jpg").write_bytes(b"still")
                (project / "b.mp4").write_bytes(b"video")
                return [project / "a.jpg", project / "b.mp4"]

        for old in ("post-1.jpg", "post-2.jpg", "post-3.mp4"):
            (self.folder / old).write_bytes(b"old")
        with mock.patch.object(render.renderer, "current", VideoRenderer):
            render.slides(self.folder, mock.Mock())
        self.assertEqual(
            sorted(path.name for path in self.folder.glob("post-*")), ["post-1.jpg", "post-2.mp4"]
        )
        self.assertEqual(
            [path.name for path in handoff.slide_files(self.folder)], ["post-1.jpg", "post-2.mp4"]
        )
        self.assertEqual(handoff.carousel_problems(self.folder, 2), [])

    def test_a_slide_both_jpeg_and_mp4_is_not_a_ready_carousel(self) -> None:
        for name in ("post-1.jpg", "post-1.mp4", "post-2.jpg"):
            (self.folder / name).write_bytes(b"x")
        self.assertEqual(
            handoff.carousel_problems(self.folder, 2),
            ["carousel: slide 1 is both post-1.jpg and post-1.mp4: render the carousel again"],
        )


if __name__ == "__main__":
    unittest.main()
