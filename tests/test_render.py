"""Il controllo dei riquadri dopo quello di HyperFrames."""

import unittest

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
