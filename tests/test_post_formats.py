"""The formats of one post (`formats` of copy.json, or page.formats without it) in check, fill,
render and handoff, and the readiness of the carousel slide by slide."""

import json
import shutil
import unittest

from .examples import run_cli
from .test_handoff import HandoffProjectTest


class PostFormatsTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        # The Spati page: reels and carousels.
        self.write_config(formats=("reel", "carousel"))

    def handoff(self, post: str) -> dict:
        raw, code = run_cli("handoff", post, "--json")
        self.assertEqual(code, 0, code)
        return json.loads(raw)

    def render(self, *args: str) -> None:
        _, code = run_cli("render", *args)
        self.assertEqual(code, 0, code)

    def test_a_carousel_only_post_is_ready_with_its_slides_and_caption_and_gets_no_reel(self):
        self.write_explainer("skydive", slide_count=7, formats=["carousel"])
        self.render("skydive")
        out = self.root / "out/skydive"
        self.assertFalse((out / "reel.mp4").exists())
        self.assertFalse((out / "reel").exists())
        item = self.handoff("skydive")
        self.assertEqual(len(item["creative"]["slides"]), 9)
        self.assertEqual(len(item["carousel"]["files"]), 9)
        self.assertEqual(item["formats"], ["carousel"])
        self.assertTrue(item["ready"])
        self.assertEqual(item["missing"], [])
        self.assertEqual(item["problems"], [])

    def test_a_missing_slide_is_named_even_when_an_old_extra_slide_keeps_the_count(self):
        self.write_explainer("skydive", slide_count=7, formats=["carousel"])
        self.render("skydive")
        out = self.root / "out/skydive"
        (out / "post-5.jpg").unlink()
        (out / "post-10.jpg").write_bytes(b"old slide")
        self.assertEqual(len(list(out.glob("post-*.jpg"))), 9)
        item = self.handoff("skydive")
        self.assertFalse(item["ready"])
        self.assertEqual(item["missing"], ["carousel"])
        self.assertIn(f"carousel: slide 5 is missing ({out / 'post-5.jpg'})", item["problems"])
        self.assertIn(
            "carousel: post-10.jpg is not one of the 9 slides of the post: render the carousel "
            "again",
            item["problems"],
        )
        summary, _ = run_cli("handoff", "skydive")
        self.assertIn("ready: no (missing carousel)", summary)
        self.assertIn("carousel: slide 5 is missing", summary)

    def test_an_empty_slide_is_not_ready(self):
        self.write_explainer("skydive", slide_count=7, formats=["carousel"])
        self.render("skydive")
        (self.root / "out/skydive/post-3.jpg").write_bytes(b"")
        item = self.handoff("skydive")
        self.assertFalse(item["ready"])
        self.assertIn(
            f"carousel: slide 3 is empty ({self.root / 'out/skydive/post-3.jpg'})",
            item["problems"],
        )

    def test_a_missing_caption_is_reported(self):
        self.write_explainer("skydive", slide_count=7, formats=["carousel"])
        self.render("skydive")
        (self.root / "out/skydive/caption.txt").unlink()
        item = self.handoff("skydive")
        self.assertFalse(item["ready"])
        self.assertEqual(item["missing"], ["caption"])

    def test_a_reel_only_post_is_ready_without_a_carousel(self):
        self.write_explainer("reel-only", slide_count=2, formats=["reel"])
        out = self.root / "out/reel-only"
        out.mkdir(parents=True)
        (out / "reel.mp4").write_bytes(b"fake-mp4")
        (out / "caption.txt").write_text("caption\n")
        item = self.handoff("reel-only")
        self.assertEqual(item["formats"], ["reel"])
        self.assertTrue(item["ready"])
        self.assertEqual(item["missing"], [])

    def test_without_the_field_the_post_keeps_the_page_formats_and_misses_the_reel(self):
        self.write_explainer("both", slide_count=2)
        self.render("both", "carousel")
        self.render("both", "caption")
        item = self.handoff("both")
        self.assertEqual(item["formats"], ["reel", "carousel"])
        self.assertFalse(item["ready"])
        self.assertEqual(item["missing"], ["reel"])

    def test_render_and_fill_without_the_field_keep_the_page_formats(self):
        self.write_explainer("both", slide_count=2)
        self.render("both")
        out = self.root / "out/both"
        self.assertTrue((out / "reel.mp4").is_file())
        self.assertTrue((out / "post-1.jpg").is_file())
        self.assertFalse((out / "image.jpg").exists())

    def test_fill_builds_only_the_projects_of_the_post_formats(self):
        self.write_explainer("skydive", slide_count=2, formats=["carousel"])
        printed, code = run_cli("fill", "skydive")
        self.assertEqual(code, 0, code)
        self.assertEqual(printed.splitlines(), [str(self.root / "out/skydive/carousel")])

    def test_an_explicit_piece_still_renders_when_the_post_does_not_ask_for_it(self):
        self.write_explainer("skydive", slide_count=2, formats=["carousel"])
        self.render("skydive", "reel")
        self.assertTrue((self.root / "out/skydive/reel.mp4").is_file())
        # The handoff stays on the formats of the post: the extra reel does not make it ready.
        item = self.handoff("skydive")
        self.assertEqual(item["formats"], ["carousel"])
        self.assertEqual(item["missing"], ["carousel", "caption"])

    def test_a_published_post_stays_published_without_its_local_files(self):
        self.write_explainer("old", slide_count=2, formats=["carousel"])
        shutil.move(self.root / "content/drafts/old", self.root / "content/published/old")
        item = self.handoff("old")
        self.assertEqual(item["state"], "published")
        self.assertFalse(item["ready"])
        self.assertEqual(item["missing"], ["carousel", "caption"])

    def test_check_accepts_a_valid_list(self):
        self.write_explainer("skydive", slide_count=2, formats=["carousel", "image"])
        printed, code = run_cli("check", "skydive")
        self.assertEqual(code, 0, code)
        self.assertEqual(printed, "skydive: the rules hold\n")

    def test_a_wrong_list_stops_check_fill_render_and_handoff_with_the_reason(self):
        folder = self.root / "content/drafts/bad"
        for formats, reason in (
            ([], "formats in copy.json is empty: leave it out to use page.formats"),
            (["reel", "gif"], "formats in copy.json has unknown formats: gif"),
            (["carousel", "carousel"], "formats in copy.json repeats carousel"),
            ("carousel", "formats in copy.json is a list of formats"),
        ):
            self.write_explainer("bad", slide_count=2, formats=formats)
            for command in ("check", "fill", "render", "handoff"):
                with self.subTest(formats=formats, command=command):
                    printed, code = run_cli(command, "bad")
                    self.assertEqual(printed, "")
                    self.assertIsInstance(code, str)
                    self.assertTrue(code.startswith(f"bad: {reason}"), code)
                    self.assertIn("reel, carousel, image", code)
                    self.assertFalse((self.root / "out/bad").exists())
        self.assertTrue(folder.is_dir())


if __name__ == "__main__":
    unittest.main()
