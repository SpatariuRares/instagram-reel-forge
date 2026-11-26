"""The skills follow the Page Type Preset (#42): they read what to run, the copy rules and the main
metric from `page.preset` of `reelforge info --json`, and none keeps its own list of page types.
The prose itself is checked by hand; these checks keep the skills pointed at the preset."""

import re
import unittest

from reelforge import page_types
from tests.test_plugin import source

# The skills and the agent of the post flow, which read the preset.
FLOW = (
    "prepare-post",
    "post-writer",
    "copywriter",
    "substance",
    "find-meme",
    "reel-critic",
    "director",
)


class PresetTest(unittest.TestCase):
    def test_prepare_post_runs_the_critiques_of_the_preset(self) -> None:
        self.assertIn("`page.preset.critiques`", source("prepare-post"))

    def test_find_meme_and_substance_run_only_when_the_preset_lists_them(self) -> None:
        for name in ("find-meme", "substance"):
            with self.subTest(name=name):
                self.assertRegex(source(name), r"only\s+when\s+`page\.preset\.critiques`\s+lists")

    def test_the_copywriter_applies_the_copy_rules_of_the_page_type(self) -> None:
        text = source("copywriter")
        self.assertIn("`page.preset.copy_rules`", text)
        self.assertRegex(text, r"caption\s+without\s+(a|one)\s+CTA\s+fails")

    def test_the_post_writer_writes_by_the_copy_rules_of_the_page_type(self) -> None:
        self.assertIn("`page.preset.copy_rules`", source("post-writer"))

    def test_the_reel_critic_names_the_main_metric(self) -> None:
        self.assertIn("`page.preset.metric`", source("reel-critic"))

    def test_no_skill_keeps_its_own_list_of_page_types(self) -> None:
        for name in FLOW:
            for page_type in page_types.names():
                with self.subTest(name=name, page_type=page_type):
                    named = re.compile(rf"`{page_type}`|\b{page_type} pages?\b", re.IGNORECASE)
                    self.assertNotRegex(source(name), named)
