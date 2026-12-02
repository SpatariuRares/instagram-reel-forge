"""The news-recap Page Type (#76) through the preset seam: `init --page-type news-recap` writes
its formats and post type, `info --json` gives its resolved preset, a brand pack `[preset]`
overrides it, and a post without `format` takes its model."""

import json
import shutil
import sys
import tomllib

from reelforge import brand, models
from tests.examples import work_in
from tests.test_init import EXAMPLES, Project

# The news-recap preset, as the ticket gives it: the reel first, then the carousel.
NEWS_RECAP = {
    "model": "news-recap",
    "post_type": "news-recap",
    "formats": ["reel", "carousel"],
    "metric": "follows",
}


class NewsRecapPresetTest(Project):
    def setUp(self) -> None:
        super().setUp()
        done = self.reelforge(
            "init", "--language", "en", "--name", "X", "--page-type", "news-recap"
        )
        self.assertEqual(done.returncode, 0, done.stderr)

    def preset(self) -> dict:
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        page = json.loads(done.stdout)["page"]
        self.assertEqual(page["type"], "news-recap")
        return page["preset"]

    def test_init_writes_the_news_recap_formats_and_post_type(self) -> None:
        written = tomllib.loads((self.root / "reelforge.toml").read_text())
        self.assertEqual(written["page"]["type"], "news-recap")
        self.assertEqual(written["page"]["formats"], ["reel", "carousel"])
        self.assertEqual(written["post_types"], {"news-recap": {"model": "news-recap"}})

    def test_info_gives_the_news_recap_preset(self) -> None:
        preset = self.preset()
        self.assertEqual({key: preset[key] for key in NEWS_RECAP}, NEWS_RECAP)
        self.assertTrue(preset["critiques"])
        self.assertTrue(any("source" in rule for rule in preset["copy_rules"]))
        self.assertTrue(preset["description"])
        self.assertNotIn("\n", preset["description"])

    def test_init_offers_it_with_its_description(self) -> None:
        description = self.preset()["description"]
        done = self.reelforge("init", "--help", cwd=self.write_answers({}).parent)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f"news-recap: {description}", " ".join(done.stdout.split()))

    def test_a_brand_pack_preset_override_changes_only_the_fields_it_names(self) -> None:
        engine = self.preset()
        pack = self.root / "brand/brand.toml"
        pack.write_text(pack.read_text() + '\n[preset]\nmetric = "shares"\n')
        self.assertEqual(self.preset(), {**engine, "metric": "shares"})

    def test_a_post_without_format_takes_the_news_recap_model(self) -> None:
        work_in(self, self.root)
        brand.current.cache_clear()
        self.addCleanup(brand.current.cache_clear)
        self.assertEqual(models.model_of({"name": "A post"}).name, "news-recap")
        # An explicit format of another engine model still picks that one.
        self.assertEqual(models.model_of({"format": "promo"}).name, "promo")


class NewsRecapExampleTest(Project):
    """The bundled news-recap example post, on the example brand pack and source of facts."""

    def test_the_example_news_recap_checks_and_fills(self) -> None:
        post = "week-in-review"
        source = (
            f"{sys.executable} {EXAMPLES / 'facts/from_file.py'} {EXAMPLES / 'facts/facts.json'}"
        )
        done = self.reelforge(
            "init", "--language", "en", "--brand-from", str(EXAMPLES / "brand"),
            "--page-type", "news-recap", "--facts-command", f"news-recap={source}",
        )  # fmt: skip
        self.assertEqual(done.returncode, 0, done.stderr)
        done = self.reelforge("facts", "news-recap", post)
        self.assertEqual(done.returncode, 0, done.stderr)
        folder = self.root / "content/drafts" / post
        shutil.copy(EXAMPLES / "posts" / post / "copy.json", folder)
        done = self.reelforge("check", post)
        self.assertEqual(done.returncode, 0, done.stderr)
        done = self.fill(post)
        self.assertEqual(done.returncode, 0, done.stderr)
        copy = json.loads((folder / "copy.json").read_text())
        for format in ("carousel", "reel"):
            with self.subTest(format=format):
                page = (self.root / "out" / post / format / "index.html").read_text()
                for item in copy["news"]:
                    self.assertIn(item["headline"], page)
