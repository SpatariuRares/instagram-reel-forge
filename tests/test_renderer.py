"""The Renderer boundary: `fill` and `render` reach the Renderer of `providers.renderer` only
through the registry (renderer.ADAPTERS). With a fake Renderer in place of HyperFrames the Engine
hands it the Scene Plans and gets the files back, and nothing of HyperFrames runs."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from reelforge import compose, config, models, render, renderer
from reelforge.loudness import Loudness

EXAMPLE = models.EXPLAINER_MODEL.name


class FakeRenderer:
    """A Renderer that writes one line per project and remembers what the Engine handed it."""

    name = "fake"
    calls: list[tuple] = []

    def carousel(self, project: Path, post: dict, plan: compose.CarouselPlan) -> None:
        self.calls.append(("carousel", project, plan))
        (project / "fake.txt").write_text(f"{plan.total} slides\n")

    def reel(self, project: Path, post: dict, plan: compose.ReelPlan) -> None:
        self.calls.append(("reel", project, plan))
        (project / "fake.txt").write_text(f"{plan.seconds:g} seconds\n")

    def image(self, project: Path, post: dict, plan: compose.ImagePlan) -> None:
        self.calls.append(("image", project, plan))
        (project / "fake.txt").write_text(f"{plan.block}\n")

    def snapshot(self, project: Path, plan: compose.ImagePlan) -> Path:
        self.calls.append(("snapshot", project, plan))
        captured = project / "captured.jpg"
        captured.write_bytes(b"single frame")
        return captured

    def check(self, project: Path, label: str) -> None:
        self.calls.append(("check", project, label))

    def video(self, project: Path, target: Path) -> None:
        self.calls.append(("video", project, target))
        target.write_text("mp4")

    def slides(self, project: Path, plan: compose.CarouselPlan) -> list[Path]:
        self.calls.append(("slides", project, plan))
        images = []
        for slide in plan.slides:
            image = project / f"shot-{slide.number}.jpg"
            image.write_text(f"slide {slide.number}")
            images.append(image)
        return images

    def block_problem(self, block) -> None:
        return None


class FakeRendererTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.content = render.examples_of(models.EXPLAINER_MODEL)
        FakeRenderer.calls = []
        # The project's Renderer is the default one, HyperFrames: the fake takes its place.
        self.assertEqual(config.project().providers["renderer"], "hyperframes")
        for patch in (
            mock.patch.dict(renderer.ADAPTERS, {"hyperframes": FakeRenderer}),
            # Nothing of HyperFrames runs: no npx, no ffmpeg.
            mock.patch("subprocess.run", lambda *a, **k: self.fail(f"ran {a}")),
            mock.patch.object(render, "music", lambda *a: None),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def fill(self) -> None:
        with redirect_stdout(io.StringIO()):
            render.prepare(EXAMPLE, self.content, self.out)

    def test_fill_hands_the_renderer_the_scene_plans_for_the_configured_formats(self) -> None:
        self.fill()
        post = render.composed(EXAMPLE, self.content)
        model = models.model_of(post)
        folder = self.out / EXAMPLE
        self.assertEqual(
            FakeRenderer.calls,
            [
                ("carousel", folder / "carousel", compose.carousel_plan(model.carousel(post))),
                ("reel", folder / "reel", compose.reel_plan(post, model.reel(post))),
                (
                    "image",
                    folder / "image",
                    compose.ImagePlan({"kind": "copertina"}, "copertina", 1),
                ),
            ],
        )
        # The projects hold what the Renderer wrote, and nothing of HyperFrames.
        self.assertEqual((folder / "carousel/fake.txt").read_text(), "7 slides\n")
        self.assertEqual((folder / "reel/fake.txt").read_text(), "26 seconds\n")
        self.assertEqual((folder / "image/fake.txt").read_text(), "copertina\n")
        for format in ("carousel", "reel", "image"):
            for name in ("index.html", "hyperframes.json", "package.json"):
                self.assertFalse((folder / format / name).exists(), f"{format}/{name}")

    def test_render_checks_configured_projects_and_gets_the_media_back(self) -> None:
        self.fill()
        folder = self.out / EXAMPLE
        # A slide of a previous, longer render.
        (folder / "post-9.jpg").write_text("old")
        normalized = []

        def normalize(target: Path) -> Loudness:
            normalized.append(target)
            return Loudness(-15.0, -2.0)

        FakeRenderer.calls = []
        with (
            mock.patch.object(render, "has_audio", lambda _: True),
            mock.patch.object(render.loudness, "silent", lambda _: False),
            mock.patch.object(render.loudness, "normalize", normalize),
            mock.patch.object(render.motion, "motion", lambda _: None),
            mock.patch.object(render.motion, "problems", lambda _: []),
        ):
            render.render(EXAMPLE, self.content, self.out)
        names = [call[:2] for call in FakeRenderer.calls]
        self.assertEqual(
            names,
            [
                ("check", folder / "carousel"),
                ("check", folder / "reel"),
                ("check", folder / "image"),
                ("video", folder / "reel"),
                ("slides", folder / "carousel"),
                ("snapshot", folder / "image"),
            ],
        )
        # The level is checked on the video the Renderer made, where the Engine asked for it.
        self.assertEqual(FakeRenderer.calls[3][2], folder / "reel.mp4")
        self.assertEqual(normalized, [folder / "reel.mp4"])
        # The slides the Renderer took, in order, become post-N.jpg; the old ones go.
        slides = sorted(folder.glob("post-*.jpg"), key=lambda p: int(p.stem.split("-")[1]))
        self.assertEqual([p.read_text() for p in slides], [f"slide {n}" for n in range(1, 8)])
        self.assertEqual((folder / "image.jpg").read_bytes(), b"single frame")
        self.assertEqual((folder / "caption.txt").read_text()[-1], "\n")


if __name__ == "__main__":
    unittest.main()
