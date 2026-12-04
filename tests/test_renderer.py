"""The Renderer boundary: `fill` and `render` reach the Renderer of `providers.renderer` only
through the registry (renderer.ADAPTERS). With a fake Renderer in place of HyperFrames the Engine
hands it the Scene Plans and gets the files back, and nothing of HyperFrames runs."""

import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelforge import brand, compose, config, models, plans, render, renderer
from reelforge.loudness import Loudness
from reelforge.media_probe import MemoryProbe
from reelforge.paths import post_folder

from .test_voiceover import write_timings, write_wav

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
        # The plan hands sources, not paths inside a Renderer folder (ADR-0001).
        for sound in sounds_of(plan):
            source = Path(sound.src)
            assert source.is_absolute(), f"{sound.id}: {sound.src} is not absolute"
            assert source.is_file(), f"{sound.id}: {sound.src} does not exist"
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


def sounds_of(plan: compose.ReelPlan) -> list:
    """Every sound of the reel Scene Plan: the music, the Voiceover, the cuts and the scenes."""
    return [
        *filter(None, (plan.music, plan.voiceover)),
        *filter(None, (cut.whoosh for cut in plan.cuts)),
        *(sound for scene in plan.scenes for sound in scene.sounds),
    ]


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
        planned = plans.of(EXAMPLE, post, self.content, config.project().formats)
        folder = self.out / EXAMPLE
        self.assertEqual(
            FakeRenderer.calls,
            [
                ("carousel", folder / "carousel", planned.carousel),
                ("reel", folder / "reel", planned.reel),
                ("image", folder / "image", planned.image),
            ],
        )
        self.assertEqual(
            (planned.image.slide, planned.image.block, planned.image.seconds),
            ({"kind": "cover"}, "cover", 1),
        )
        # The projects hold what the Renderer wrote, and nothing of HyperFrames.
        self.assertEqual((folder / "carousel/fake.txt").read_text(), "7 slides\n")
        self.assertEqual((folder / "reel/fake.txt").read_text(), "26 seconds\n")
        self.assertEqual((folder / "image/fake.txt").read_text(), "cover\n")
        for format in ("carousel", "reel", "image"):
            for name in ("index.html", "hyperframes.json", "package.json"):
                self.assertFalse((folder / format / name).exists(), f"{format}/{name}")

    def test_render_checks_configured_projects_and_gets_the_media_back(self) -> None:
        self.fill()
        handed = {call[0]: call[2] for call in FakeRenderer.calls}
        folder = self.out / EXAMPLE
        # A slide of a previous, longer render.
        (folder / "post-9.jpg").write_text("old")
        probe = MemoryProbe(levels={folder / "reel.mp4": Loudness(-16.0, -3.0)})
        FakeRenderer.calls = []
        render.render(EXAMPLE, self.content, self.out, probe=probe)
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
        self.assertEqual(probe.measured, [folder / "reel.mp4"])
        # The slides and the image come from the plans `fill` handed the Renderer.
        self.assertEqual(FakeRenderer.calls[4][2], handed["carousel"])
        self.assertEqual(FakeRenderer.calls[5][2], handed["image"])
        # The slides the Renderer took, in order, become post-N.jpg; the old ones go.
        slides = sorted(folder.glob("post-*.jpg"), key=lambda p: int(p.stem.split("-")[1]))
        self.assertEqual([p.read_text() for p in slides], [f"slide {n}" for n in range(1, 8)])
        self.assertEqual((folder / "image.jpg").read_bytes(), b"single frame")
        self.assertEqual((folder / "caption.txt").read_text()[-1], "\n")


class StagedSourcesTest(unittest.TestCase):
    """Every plan carries where its presenter poses, illustrations and cover art come from; the
    Engine writes nothing into the Renderer's projects, the Renderer stages them (ADR-0001)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.content = render.examples_of(models.EXPLAINER_MODEL)
        FakeRenderer.calls = []
        for patch in (
            mock.patch.dict(renderer.ADAPTERS, {"hyperframes": FakeRenderer}),
            mock.patch("subprocess.run", lambda *a, **k: self.fail(f"ran {a}")),
            mock.patch.object(render, "music", lambda *a: None),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_plans_carry_the_sources_and_the_projects_hold_only_what_the_renderer_wrote(
        self,
    ) -> None:
        with redirect_stdout(io.StringIO()):
            render.prepare(EXAMPLE, self.content, self.out)
        pack = brand.current()
        figure = (post_folder(EXAMPLE, self.content) / "figura.png").absolute()
        for format, project, plan in FakeRenderer.calls:
            sources = plan.sources
            self.assertEqual(sources.presenter.folder, (pack.presenter.folder / "base").absolute())
            self.assertIn(pack.presenter.roles["greet"], sources.presenter.poses, format)
            self.assertEqual(sources.illustrations, (figure,), format)
            self.assertEqual(sources.cover.art, pack.art, format)
            self.assertIn(sources.cover.hook_size, (88, 100), format)
            self.assertEqual(sorted(p.name for p in project.iterdir()), ["fake.txt"], format)


class SoundSourcesTest(unittest.TestCase):
    """The reel Scene Plan carries where its sounds, music and Voiceover come from, not where a
    Renderer keeps them."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.out = root / "out"
        # The example post, voiced, in a content folder of the test.
        self.content = root / "content"
        example = render.examples_of(models.EXPLAINER_MODEL)
        shutil.copytree(post_folder(EXAMPLE, example), self.content / EXAMPLE)
        voices = self.content / EXAMPLE / "voices"
        write_wav(voices / "voice.wav", 4.5)
        write_timings(voices / "timings.json", (0.0, 2.5))
        # The brand pack's effects and its music, outside any Renderer project.
        effects = root / "brand/effects"
        (effects / "cuts").mkdir(parents=True)
        (effects / "chime.wav").write_bytes(b"chime")
        (effects / "cuts/swish.wav").write_bytes(b"swish")
        self.track = root / "brand/music/track.mp3"
        self.track.parent.mkdir()
        self.track.write_bytes(b"music")
        pack = replace(
            brand.current(),
            sfx=effects,
            sfx_roles={"sticker": "chime.wav", "cut": "cuts/swish.wav"},
        )
        FakeRenderer.calls = []
        for patch in (
            mock.patch.dict(renderer.ADAPTERS, {"hyperframes": FakeRenderer}),
            mock.patch("subprocess.run", lambda *a, **k: self.fail(f"ran {a}")),
            mock.patch.object(brand, "current", lambda: pack),
            mock.patch.object(render, "music", lambda *a: self.track),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_reel_plan_points_every_sound_to_its_absolute_source(self) -> None:
        with redirect_stdout(io.StringIO()):
            render.prepare(EXAMPLE, self.content, self.out, formats=("reel",))
        ((_, project, plan),) = FakeRenderer.calls
        self.assertEqual(plan.music.src, str(self.track))
        voice = self.content / EXAMPLE / "voices/voice.wav"
        self.assertEqual(plan.voiceover.src, str(voice.absolute()))
        sources = {Path(sound.src).name for sound in sounds_of(plan)}
        self.assertEqual(sources, {"track.mp3", "voice.wav", "chime.wav", "swish.wav"})
        # The Engine leaves the Renderer's folder to the Renderer: no voice.wav, no music.
        self.assertFalse((project / "assets/voice.wav").exists())
        self.assertFalse((project / "assets/music.mp3").exists())


if __name__ == "__main__":
    unittest.main()
