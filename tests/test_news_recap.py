"""The engine news-recap model of the news-recap page: 3 to 5 news items, each a headline, one
line and its source from facts.json, composed from copy.json and turned into its Scene Plans: a
reel whose length follows the news (each item its own reading time) and a carousel with one slide
per item after the cover."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from reelforge import compose, content, models

ROOT = Path(__file__).resolve().parent.parent

SOURCES = [f"https://news{n}.example/story" for n in range(1, 6)]
FACTS = {"research": [{"url": url, "fact": f"Story {n}"} for n, url in enumerate(SOURCES, 1)]}
POSES = ("presenta", "spiega", "indica")


def item(n: int) -> dict:
    return {
        "tag": f"Story {n}",
        "headline": f"Headline number {n}",
        "line": f"What happened in story {n}, in one line.",
        "source": SOURCES[n - 1],
        "pose": POSES[(n - 1) % 3],
    }


def recap(count: int, **fields: object) -> dict:
    """A news recap with `count` news items, and `fields` in place of the default ones."""
    return {
        "format": "news-recap",
        "name": "The week",
        "hook": "Five things that happened this week. 📰",
        "emoji": "📰",
        "news": [item(n) for n in range(1, count + 1)],
        "caption": "Five things that happened this week. 📰\n\nFollow for next week.",
    } | fields


def composed(copy: dict) -> dict:
    """The post of `copy` with FACTS, composed by its model from a post folder."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "week").mkdir()
        (folder / "week/copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        (folder / "week/facts.json").write_text(json.dumps(FACTS, ensure_ascii=False))
        return content.composed("week", folder)


class NewsRecapTest(unittest.TestCase):
    def stop(self, copy: dict) -> str:
        """The message the composition of `copy` stops with."""
        with self.assertRaises(SystemExit) as end:
            composed(copy)
        return str(end.exception.code)

    def test_a_news_recap_gives_one_reel_scene_per_news_item(self) -> None:
        post = composed(recap(4))
        model = models.model_of(post)
        self.assertEqual(model.name, "news-recap")
        reel = compose.reel_plan(post, model.reel(post))
        # The cover, one scene per news item, then the closing block of the test brand pack.
        self.assertEqual(
            [scene.block for scene in reel.scenes],
            ["cover", "point", "point", "point", "point", "closing"],
        )
        self.assertEqual(
            [scene.slide["title"] for scene in reel.scenes[1:5]],
            [f"Headline number {n}" for n in range(1, 5)],
        )
        self.assertEqual(reel.scenes[1].slide["text"], "What happened in story 1, in one line.")
        self.assertEqual(reel.scenes[1].slide["source"], SOURCES[0])

    def test_the_carousel_is_the_cover_then_one_slide_per_news_item(self) -> None:
        post = composed(recap(3))
        carousel = compose.carousel_plan(models.model_of(post).carousel(post))
        self.assertEqual(
            [(slide.block, slide.number) for slide in carousel.slides],
            [("cover", 1), ("point", 2), ("point", 3), ("point", 4), ("closing", 5)],
        )
        self.assertEqual(carousel.slides[3].slide["title"], "Headline number 3")

    def test_a_news_recap_with_fewer_than_3_or_more_than_5_items_stops(self) -> None:
        for count in (2, 6):
            with self.subTest(count=count):
                self.assertEqual(
                    self.stop(recap(5, news=[item(n % 5 + 1) for n in range(count)])),
                    f"copy.json of week: «news» has {count} news items, a news recap has 3 to 5",
                )

    def test_a_news_item_whose_source_is_not_in_facts_json_stops(self) -> None:
        news = recap(3)["news"]
        news[1] = news[1] | {"source": "https://elsewhere.example/"}
        self.assertEqual(
            self.stop(recap(3, news=news)),
            "the slides of The week do not work:\nslide 2 (Headline number 2): the source is not "
            "among the research facts in facts.json",
        )

    def test_a_news_item_whose_source_is_not_a_text_stops(self) -> None:
        for source in (42, ["https://news1.example/story"]):
            with self.subTest(source=source):
                news = recap(3)["news"]
                news[1] = news[1] | {"source": source}
                self.assertEqual(
                    self.stop(recap(3, news=news)),
                    "copy.json of week: news 2 (Headline number 2): «source» is not a text, every "
                    "news item has its source, the URL of a research fact in facts.json",
                )

    def test_a_news_item_without_a_tag_is_tagged_with_the_site_of_its_source(self) -> None:
        news = [{k: v for k, v in entry.items() if k != "tag"} for entry in recap(3)["news"]]
        news[1] = news[1] | {"source": "https://www.news2.example/story"}
        facts = {"research": [*FACTS["research"], {"url": news[1]["source"], "fact": "Story 2"}]}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "week").mkdir()
            (folder / "week/copy.json").write_text(json.dumps(recap(3, news=news)))
            (folder / "week/facts.json").write_text(json.dumps(facts))
            post = content.composed("week", folder)
        self.assertEqual(
            [slide["tag"] for slide in models.model_of(post).carousel(post) if "source" in slide],
            ["news1.example", "news2.example", "news3.example"],
        )

    def test_a_news_item_keeps_the_tag_it_picks(self) -> None:
        post = composed(recap(3))
        self.assertEqual(
            [slide["tag"] for slide in models.model_of(post).carousel(post) if "source" in slide],
            ["Story 1", "Story 2", "Story 3"],
        )

    def test_a_news_item_without_its_source_stops(self) -> None:
        news = recap(3)["news"]
        news[2] = {key: value for key, value in news[2].items() if key != "source"}
        self.assertEqual(
            self.stop(recap(3, news=news)),
            "copy.json of week: news 3 (Headline number 3): «source» missing, every news item "
            "has a headline, one line and its source in facts.json",
        )

    def test_the_reel_lasts_as_long_as_its_news_with_no_fixed_total(self) -> None:
        # Each news item stays for its own reading time, like any point (11 words: the 4-second
        # minimum), so the reel is the cover, the items and the closing, whatever the count.
        for count in (3, 4, 5):
            with self.subTest(count=count):
                post = composed(recap(count))
                model = models.model_of(post)
                reel = compose.reel_plan(post, model.reel(post))
                self.assertEqual([scene.seconds for scene in reel.scenes[1:-1]], [4] * count)
                self.assertEqual(reel.seconds, sum(scene.seconds for scene in reel.scenes))
                self.assertEqual(reel.seconds, model.reel_seconds(post))

    def test_a_news_scene_is_never_padded_beyond_its_reading_time(self) -> None:
        news = recap(3)["news"]
        news[0] = news[0] | {"line": " ".join(["word"] * 33)}
        post = composed(recap(3, news=news))
        reel = compose.reel_plan(post, models.model_of(post).reel(post))
        # 36 words: 1 + 36 / 6 = 7 seconds; the others keep their 4.
        self.assertEqual([scene.seconds for scene in reel.scenes[1:-1]], [7, 4, 4])

    def test_the_first_scene_of_a_news_recap_is_the_cover(self) -> None:
        copy = {"format": "news-recap", "hook": recap(3)["hook"]}
        self.assertEqual(content.first_scene(copy), 3)


class FreshInterpreterTest(unittest.TestCase):
    def test_the_news_recap_module_imports_and_composes_on_its_own(self) -> None:
        # In a fresh interpreter the news_recap module is the first import, with its own rules:
        # no hidden import order, and importing it does not reach the shared content module.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "week").mkdir()
            (folder / "week/copy.json").write_text(json.dumps(recap(3), ensure_ascii=False))
            (folder / "week/facts.json").write_text(json.dumps(FACTS, ensure_ascii=False))
            code = (
                "import json, sys\n"
                "from pathlib import Path\n"
                "from reelforge.models.news_recap import FIELDS, ITEM_FIELDS, ITEMS, MODEL\n"
                f"folder = Path({str(folder)!r})\n"
                "copy = json.loads((folder / 'week/copy.json').read_text())\n"
                "print('reelforge.content' in sys.modules)\n"
                "post = MODEL.compose('week', folder / 'week', copy)\n"
                "print(post['hook_text'])\n"
            )
            done = subprocess.run(
                [sys.executable, "-P", "-c", code],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            done.stdout.splitlines(), ["False", "Five things that happened this week."]
        )
