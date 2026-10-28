"""Il controllo dei riquadri dopo quello di HyperFrames."""

import tempfile
import unittest
from pathlib import Path

from auxio_social import render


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


class ClearSlidesTest(unittest.TestCase):
    def test_the_slides_of_the_previous_render_go_and_the_rest_stays(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("post-1.jpg", "post-10.jpg", "reel.mp4", "caption.txt"):
                (folder / name).write_text("")
            render.clear_slides(folder)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["caption.txt", "reel.mp4"])
