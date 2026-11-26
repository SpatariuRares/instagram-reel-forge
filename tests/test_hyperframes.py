"""The HyperFrames Renderer outside its pages (tests/test_compose.py): the layout check after the
HyperFrames one, the times of the slides and the pinned version of every npx call."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import hyperframes, models, render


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


if __name__ == "__main__":
    unittest.main()
