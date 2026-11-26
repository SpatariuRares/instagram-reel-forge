"""The layout check after the HyperFrames one."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import models, render
from reelforge.loudness import Loudness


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
            render.layout_problems(report),
            ["15.9 s, div.card: Element extends outside a clipping layout container."],
        )

    def test_a_clean_report_has_no_problems(self) -> None:
        self.assertEqual(render.layout_problems({"layout": {"findings": []}}), [])


class PartsTest(unittest.TestCase):
    def test_only_the_caption_rewrites_the_caption_and_leaves_the_rest(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(render, "composed", lambda *a: {"caption": "Nuova"}),
            mock.patch.object(render.subprocess, "run", lambda *a, **k: self.fail(a)),
        ):
            folder = Path(tmp) / "00000000001"
            folder.mkdir()
            for name in ("post-1.jpg", "reel.mp4", "caption.txt"):
                (folder / name).write_text("prima")
            render.render("00000000001", Path(tmp), Path(tmp), [render.CAPTION])
            self.assertEqual((folder / "caption.txt").read_text(), "Nuova\n")
            self.assertEqual((folder / "reel.mp4").read_text(), "prima")
            self.assertEqual((folder / "post-1.jpg").read_text(), "prima")


class ReelLevelTest(unittest.TestCase):
    """The level after the render: with music the reel goes to the social level, without music
    (the silent track of assets.music) only the peak of its sound effects is checked."""

    def render_reel(
        self, silent: bool, measured: Loudness, project: Path = Path("reel")
    ) -> list[str]:
        """render_reel with HyperFrames, ffmpeg and the motion check stubbed; the normalizations."""
        normalized = []

        def normalize(target: Path) -> Loudness:
            normalized.append(target)
            return measured

        with (
            mock.patch.object(render, "hyperframes", lambda *a: None),
            mock.patch.object(render.loudness, "silent", lambda _: silent),
            mock.patch.object(render.loudness, "measure", lambda _: measured),
            mock.patch.object(render.loudness, "normalize", normalize),
            mock.patch.object(render.motion, "motion", lambda _: None),
            mock.patch.object(render.motion, "problems", lambda _: []),
        ):
            render.render_reel(project, Path("reel.mp4"), "post/reel")
        return normalized

    def test_a_silent_reel_is_not_normalized_and_passes_under_the_peak(self) -> None:
        self.assertEqual(self.render_reel(True, Loudness(-16.4, -3.0)), [])

    def test_a_silent_reel_over_the_peak_stops(self) -> None:
        with self.assertRaisesRegex(SystemExit, "peak at 2.0 dBTP"):
            self.render_reel(True, Loudness(-16.4, 2.0))

    def test_a_reel_with_music_is_normalized_and_stops_off_level(self) -> None:
        self.assertEqual(self.render_reel(False, Loudness(-15.0, -2.0)), [Path("reel.mp4")])
        with self.assertRaisesRegex(SystemExit, "audio at -16.4 LUFS"):
            self.render_reel(False, Loudness(-16.4, -3.0))

    def test_a_reel_with_a_voiceover_is_normalized_even_with_the_silent_music(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "assets").mkdir()
            (project / "assets/voice.wav").write_bytes(b"")
            normalized = self.render_reel(True, Loudness(-15.0, -2.0), project)
            self.assertEqual(normalized, [Path("reel.mp4")])
            with self.assertRaisesRegex(SystemExit, "audio at -18.0 LUFS"):
                self.render_reel(True, Loudness(-18.0, -3.0), project)


class ClearSlidesTest(unittest.TestCase):
    def test_the_slides_of_the_previous_render_go_and_the_rest_stays(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("post-1.jpg", "post-10.jpg", "reel.mp4", "caption.txt"):
                (folder / name).write_text("")
            render.clear_slides(folder)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["caption.txt", "reel.mp4"])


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
            mock.patch.object(render.subprocess, "run", run),
        ):
            # No page in the project: the times do not come from the composition.
            carousel = Path(tmp) / "00000000001" / render.CAROUSEL
            carousel.mkdir(parents=True)
            shutil.copy(render.FORMATS / "carousel" / "package.json", carousel)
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

        with mock.patch.object(render.subprocess, "run", run):
            call()
        return runs

    def test_the_check_runs_the_pinned_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = self.project(tmp, (render.FORMATS / "reel" / "package.json").read_text())
            runs = self.commands(lambda: render.check(project, "x/reel"))
        self.assertEqual(runs, [["npx", "--yes", "hyperframes@0.8.204", "check", "--json"]])

    def test_render_and_snapshot_run_the_pinned_version(self) -> None:
        package = '{"scripts": {"render": "npx --yes hyperframes@1.2.3 render"}}'
        with tempfile.TemporaryDirectory() as tmp:
            project = self.project(tmp, package)
            runs = self.commands(lambda: render.hyperframes(project, "render", "--output", "a"))
        self.assertEqual(runs, [["npx", "--yes", "hyperframes@1.2.3", "render", "--output", "a"]])

    def test_without_a_pin_it_stops_before_running_anything(self) -> None:
        for package in (None, '{"scripts": {"check": "npx --yes hyperframes check"}}'):
            with self.subTest(package=package), tempfile.TemporaryDirectory() as tmp:
                project = self.project(tmp, package)
                with (
                    mock.patch.object(render.subprocess, "run", lambda *a, **k: self.fail(a)),
                    self.assertRaises(SystemExit) as stop,
                ):
                    render.check(project, "x/reel")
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
                mock.patch.object(render.subprocess, "run", lambda *a, **k: self.fail(a)),
                self.assertRaises(SystemExit) as stop,
            ):
                render.hyperframes(project, "render")
            self.assertIn("1.0.0", str(stop.exception))
            self.assertIn("2.0.0", str(stop.exception))
