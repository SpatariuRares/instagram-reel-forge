"""The editorial series of a post (`series` of copy.json, #128): optional metadata that `check`
validates, `variants pick` keeps, the Handoff exposes and the blind reader never sees."""

import json
import unittest

from reelforge import series

from .examples import run_cli
from .test_handoff import HandoffProjectTest
from .test_reader_test import ReaderProject


class SeriesFieldTest(unittest.TestCase):
    def test_absent_is_none_and_a_nonblank_string_is_the_series(self) -> None:
        self.assertIsNone(series.of({"format": "explainer"}))
        self.assertEqual(series.of({"series": "Toolbox"}), "Toolbox")

    def test_a_blank_or_non_string_series_stops_with_the_reason(self) -> None:
        for value in ("", "   ", 3, None, ["Toolbox"], {"name": "Toolbox"}):
            with self.subTest(value=value), self.assertRaises(series.SeriesError) as stop:
                series.of({"series": value})
            self.assertIn("series in copy.json", str(stop.exception))
            self.assertIn("leave it out", str(stop.exception))


class SeriesCommandsTest(HandoffProjectTest):
    def test_check_accepts_a_series_and_stops_on_a_blank_one(self) -> None:
        self.write_explainer("post-01", 3, series="Toolbox", formats=["carousel"])
        printed, code = run_cli("check", "post-01")
        self.assertEqual(code, 0, code)
        self.write_explainer("post-01", 3, series="  ", formats=["carousel"])
        printed, code = run_cli("check", "post-01")
        self.assertIn("post-01: series in copy.json", str(code))

    def test_an_untagged_post_still_checks_and_its_handoff_has_no_series(self) -> None:
        self.write_explainer("post-01", 3, formats=["carousel"])
        printed, code = run_cli("check", "post-01")
        self.assertEqual(code, 0, code)
        live = json.loads(run_cli("handoff", "post-01", "--json")[0])
        self.assertNotIn("series", live)
        run_cli("render", "post-01")
        saved = json.loads((self.root / "out/post-01/handoff.json").read_text())
        self.assertNotIn("series", saved)

    def test_the_live_and_saved_handoff_expose_the_series_beside_the_model(self) -> None:
        self.write_explainer("post-01", 3, series="Toolbox", formats=["carousel"])
        live = json.loads(run_cli("handoff", "post-01", "--json")[0])
        self.assertEqual(live["series"], "Toolbox")
        self.assertEqual(live["model"], "explainer")
        self.assertEqual(live["formats"], ["carousel"])
        self.assertIn("series: Toolbox", run_cli("handoff", "post-01")[0])
        printed, code = run_cli("render", "post-01")
        self.assertEqual(code, 0, code)
        saved = json.loads((self.root / "out/post-01/handoff.json").read_text())
        self.assertEqual(saved["series"], "Toolbox")
        self.assertEqual(saved["model"], "explainer")

    def test_a_reel_and_a_carousel_share_a_series(self) -> None:
        self.write_explainer("post-01", 3, series="Toolbox", formats=["carousel"])
        self.write_explainer("post-02", 3, series="Toolbox", formats=["reel"])
        for post, formats in (("post-01", ["carousel"]), ("post-02", ["reel"])):
            live = json.loads(run_cli("handoff", post, "--json")[0])
            self.assertEqual((live["series"], live["formats"]), ("Toolbox", formats))

    def test_the_handoff_stops_on_a_wrong_series(self) -> None:
        self.write_explainer("post-01", 3, series=7)
        printed, code = run_cli("handoff", "post-01", "--json")
        self.assertIn("post-01: series in copy.json", str(code))


class SeriesPickTest(ReaderProject):
    def draft(self) -> dict:
        return json.loads((self.root / "content/drafts/post/copy.json").read_text())

    def tag_draft(self, value: str | None) -> None:
        copy = self.draft()
        copy.pop("series", None)
        if value is not None:
            copy["series"] = value
        (self.root / "content/drafts/post/copy.json").write_text(json.dumps(copy))

    def picked(self, variant_series: str | None, draft_series: str | None) -> tuple[dict, str]:
        """Variant 01 with `variant_series`, read, then picked over a draft with `draft_series`."""
        self.tag_draft(None)
        self.variant(1, **({"series": variant_series} if variant_series is not None else {}))
        self.read_all({1: 9})
        self.tag_draft(draft_series)
        printed, code = run_cli("variants", "pick", "post", "01")
        self.assertEqual(code, 0, printed)
        return self.draft(), printed

    def test_the_draft_series_survives_a_variant_without_it(self) -> None:
        copy, _ = self.picked(None, "Toolbox")
        self.assertEqual(copy["series"], "Toolbox")
        self.assertEqual(copy["hook"], "Variant one hook?")

    def test_the_draft_series_wins_over_a_different_variant_series(self) -> None:
        copy, printed = self.picked("Myths", "Toolbox")
        self.assertEqual(copy["series"], "Toolbox")
        kept = "the series «Toolbox» of the draft is kept, not «Myths» of the variant"
        self.assertIn(kept, printed)

    def test_an_untagged_draft_adopts_the_series_of_the_variant(self) -> None:
        copy, _ = self.picked("Toolbox", None)
        self.assertEqual(copy["series"], "Toolbox")

    def test_a_draft_with_a_wrong_series_stops_the_pick_and_keeps_its_text(self) -> None:
        self.tag_draft(None)
        self.variant(1, series="Myths")
        self.read_all({1: 9})
        self.tag_draft("  ")
        before = (self.root / "content/drafts/post/copy.json").read_text()
        printed, code = run_cli("variants", "pick", "post", "01")
        self.assertIn("series in copy.json", str(code))
        self.assertIn("fix it, then pick again", str(code))
        self.assertEqual((self.root / "content/drafts/post/copy.json").read_text(), before)
        self.assertFalse((self.root / "out/post/variants/choice.json").is_file())

    def test_untagged_on_both_sides_stays_untagged(self) -> None:
        copy, _ = self.picked(None, None)
        self.assertNotIn("series", copy)

    def test_the_reader_never_sees_the_series_and_relabelling_keeps_the_reading(self) -> None:
        self.tag_draft("Toolbox")
        self.variant(1)
        self.read_all({1: 9})
        readings = list((self.root / "out/post/variants/readings").glob("01.dev.*.json"))
        self.assertEqual(len(readings), 1)
        self.assertNotIn("Toolbox", readings[0].read_text())
        self.variant(1, series="Myths")
        state = self.check_json()
        self.assertEqual(state["to_read"], [])
        printed, code = run_cli("variants", "pick", "post", "01")
        self.assertEqual(code, 0, printed)
        self.tag_draft("Another series")
        printed, code = run_cli("check", "post")
        self.assertEqual(code, 0, code)

    def test_a_variant_with_a_blank_series_is_not_read(self) -> None:
        self.variant(1, series="")
        printed, code = run_cli("variants", "check", "post")
        self.assertIn("variant 01: not read, it does not work", printed + str(code))
        self.assertIn("series in copy.json", printed + str(code))


if __name__ == "__main__":
    unittest.main()
