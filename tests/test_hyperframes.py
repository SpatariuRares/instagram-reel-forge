"""The HyperFrames Renderer outside its pages (tests/test_compose.py): the layout check after the
HyperFrames one, the times of the slides, the pinned version of every npx call and where the reel
project keeps the sounds of its Scene Plan."""

import re
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelforge import brand, compose, hyperframes, models, render
from reelforge.voiceover import Voiceover


def finding(severity: str, time: float) -> dict:
    return {
        "severity": severity,
        "code": "container_overflow",
        "time": time,
        "selector": "div.card",
        "message": "Element extends outside a clipping layout container.",
    }


class LayoutProblemsTest(unittest.TestCase):
    def test_warnings_stop_the_render_and_entrances_pass(self) -> None:
        report = {"layout": {"findings": [finding("info", 6.2), finding("warning", 15.944)]}}
        self.assertEqual(
            hyperframes.layout_problems(report),
            ["15.9 s, div.card: Element extends outside a clipping layout container."],
        )

    def test_a_clean_report_has_no_problems(self) -> None:
        self.assertEqual(hyperframes.layout_problems({"layout": {"findings": []}}), [])


class SlideTimesTest(unittest.TestCase):
    def test_the_slides_are_taken_halfway_through_the_seconds_of_the_plan(self) -> None:
        # An explainer with two slides: the cover, the two slides and the closing of the pack.
        post = {"format": models.EXPLAINER, "slides": [{"title": "Uno"}, {"title": "Due"}]}
        runs = []

        def run(command, **kwargs):
            runs.append(command)
            return mock.Mock(returncode=0, stdout='{"layout": {"findings": []}}')

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(render, "composed", lambda *a: post),
            mock.patch.object(hyperframes.subprocess, "run", run),
        ):
            # No page in the project: the times do not come from the composition.
            carousel = Path(tmp) / "00000000001" / render.CAROUSEL
            carousel.mkdir(parents=True)
            shutil.copy(hyperframes.pages("carousel") / "package.json", carousel)
            render.render("00000000001", Path(tmp), Path(tmp), [render.CAROUSEL])
        self.assertEqual(runs[-1][3:6], ["snapshot", "--at", "0.5,1.5,2.5,3.5"])


class PinnedVersionTest(unittest.TestCase):
    """Every npx call runs the HyperFrames of the format's package.json, not the latest."""

    def project(self, tmp: str, package: str | None) -> Path:
        project = Path(tmp)
        if package is not None:
            (project / "package.json").write_text(package)
        return project

    def commands(self, call) -> list[list[str]]:
        runs = []

        def run(command, **kwargs):
            runs.append(command)
            return mock.Mock(returncode=0, stdout='{"layout": {"findings": []}}')

        with mock.patch.object(hyperframes.subprocess, "run", run):
            call()
        return runs

    def test_the_check_runs_the_pinned_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.project(tmp, (hyperframes.pages("reel") / "package.json").read_text())
            runs = self.commands(lambda: hyperframes.HyperFrames().check(project, "x/reel"))
        self.assertEqual(runs, [["npx", "--yes", "hyperframes@0.8.204", "check", "--json"]])

    def test_render_and_snapshot_run_the_pinned_version(self) -> None:
        package = '{"scripts": {"render": "npx --yes hyperframes@1.2.3 render"}}'
        with tempfile.TemporaryDirectory() as tmp:
            project = self.project(tmp, package)
            runs = self.commands(
                lambda: hyperframes.hyperframes(project, "render", "--output", "a")
            )
        self.assertEqual(runs, [["npx", "--yes", "hyperframes@1.2.3", "render", "--output", "a"]])

    def test_without_a_pin_it_stops_before_running_anything(self) -> None:
        for package in (None, '{"scripts": {"check": "npx --yes hyperframes check"}}'):
            with self.subTest(package=package), tempfile.TemporaryDirectory() as tmp:
                project = self.project(tmp, package)
                with (
                    mock.patch.object(hyperframes.subprocess, "run", lambda *a, **k: self.fail(a)),
                    self.assertRaises(SystemExit) as stop,
                ):
                    hyperframes.HyperFrames().check(project, "x/reel")
                self.assertIn("hyperframes@<version>", str(stop.exception))
                self.assertIn("package.json", str(stop.exception))

    def test_two_different_pins_stop_too(self) -> None:
        package = (
            '{"scripts": {"check": "npx --yes hyperframes@1.0.0 check",'
            ' "render": "npx --yes hyperframes@2.0.0 render"}}'
        )
        with tempfile.TemporaryDirectory() as tmp:
            project = self.project(tmp, package)
            with (
                mock.patch.object(hyperframes.subprocess, "run", lambda *a, **k: self.fail(a)),
                self.assertRaises(SystemExit) as stop,
            ):
                hyperframes.hyperframes(project, "render")
            self.assertIn("1.0.0", str(stop.exception))
            self.assertIn("2.0.0", str(stop.exception))


class ReelSoundsTest(unittest.TestCase):
    """The reel Scene Plan points to the sources of its sounds; the reel project keeps them in
    assets/, as its page has always named them."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.project = root / "reel"
        effects = root / "brand/effects"
        (effects / "cuts").mkdir(parents=True)
        (effects / "chime.wav").write_bytes(b"chime")
        (effects / "cuts/swish.wav").write_bytes(b"swish")
        self.track = root / "brand/music/track.mp3"
        self.track.parent.mkdir()
        self.track.write_bytes(b"music")
        self.voice = root / "voices/voice.wav"
        self.voice.parent.mkdir()
        self.voice.write_bytes(b"voice")
        pack = replace(
            brand.current(),
            sfx=effects,
            sfx_roles={"sticker": "chime.wav", "cut": "cuts/swish.wav"},
        )
        self.enterContext(mock.patch.object(brand, "current", lambda: pack))
        model = models.EXPLAINER_MODEL
        self.post = render.composed(model.name, render.examples_of(model))
        self.scenes = model.reel(self.post)

    def reel(self, music: str | None, voiceover: Voiceover | None) -> str:
        """The page of the reel project written from the plan with `music` and `voiceover`."""
        plan = compose.reel_plan(self.post, self.scenes, voiceover, music=music)
        self.project.mkdir(exist_ok=True)
        # The brand pack's effects folder, as the staging of a post's plan copies it.
        hyperframes.base(self.project)
        hyperframes.HyperFrames().reel(self.project, self.post, plan)
        return (self.project / "index.html").read_text()

    def test_the_sources_are_kept_in_assets_and_the_page_names_them_there(self) -> None:
        spoken = Voiceover(self.voice, 3.0, (0.0,))
        page = self.reel(str(self.track), spoken)
        sources = {
            tag[1]: tag[2]
            for tag in re.finditer(r'<audio [^>]*id="([^"]+)"[^>]*src="([^"]+)"', page)
        }
        self.assertEqual(sources["bgm"], "assets/music.mp3")
        self.assertEqual(sources["voiceover"], "assets/voice.wav")
        self.assertEqual(sources["sfx-sticker"], "assets/sfx/chime.wav")
        self.assertEqual(sources["whoosh-1"], "assets/sfx/cuts/swish.wav")
        assets = self.project / "assets"
        self.assertEqual((assets / "music.mp3").read_bytes(), b"music")
        self.assertEqual((assets / "voice.wav").read_bytes(), b"voice")
        self.assertEqual((assets / "sfx/cuts/swish.wav").read_bytes(), b"swish")

    def test_without_music_or_voiceover_the_copies_of_a_previous_fill_go(self) -> None:
        self.reel(str(self.track), Voiceover(self.voice, 3.0, (0.0,)))
        page = self.reel(None, None)
        self.assertNotIn('id="bgm"', page)
        self.assertNotIn('id="voiceover"', page)
        self.assertFalse((self.project / "assets/music.mp3").exists())
        self.assertFalse((self.project / "assets/voice.wav").exists())


if __name__ == "__main__":
    unittest.main()


class AudioFactsTest(unittest.TestCase):
    """The audio facts of a reel made without a Scene Plan, from what its project holds."""

    def test_the_adapter_returns_the_facts_of_the_reel(self) -> None:
        from reelforge.reel_checks import ReelFacts

        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            self.assertEqual(hyperframes.HyperFrames().audio(project), ReelFacts(None, False))
            (project / "assets").mkdir()
            (project / hyperframes.MUSIC_ASSET).write_bytes(b"mp3")
            (project / hyperframes.VOICE_ASSET).write_bytes(b"wav")
            self.assertEqual(
                hyperframes.HyperFrames().audio(project),
                ReelFacts(project / hyperframes.MUSIC_ASSET, True),
            )
