"""The brand pack override of the Page Type Preset (#39): the `[preset]` table of brand.toml
changes the fields it names, field by field, and the others keep the engine value. Seen through
`reelforge info --json`, the resolved preset the skills read, and through the config error of a
field the preset does not have."""

import json
import tomllib

from reelforge import brand, models
from tests.examples import work_in
from tests.test_init import Project


class PresetOverrideTest(Project):
    def setUp(self) -> None:
        super().setUp()
        self.assertEqual(self.init_example().returncode, 0)
        self.brand_file = self.root / "brand/brand.toml"

    def override(self, table: str) -> None:
        """Appends `table`, the body of a [preset] table, to the brand.toml of the project."""
        self.brand_file.write_text(self.brand_file.read_text() + "\n[preset]\n" + table)

    def preset(self) -> dict:
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["page"]["preset"]

    def test_without_an_override_the_preset_is_the_engine_one(self) -> None:
        # The educational preset, as the spec of the page types gives it.
        engine = {
            "model": "explainer",
            "post_type": "explainer",
            "formats": ["reel", "carousel"],
            "critiques": ["copywriter", "substance", "find-meme", "director", "reel-critic"],
            "metric": "saves",
        }
        self.assertNotIn("preset", tomllib.loads(self.brand_file.read_text()))
        without = self.preset()
        self.assertEqual({key: without[key] for key in engine}, engine)
        self.override("")
        self.assertEqual(self.preset(), without)

    def test_one_overridden_field_changes_and_the_others_keep_the_engine_value(self) -> None:
        engine = self.preset()
        self.override('metric = "shares"\n')
        self.assertEqual(self.preset(), {**engine, "metric": "shares"})

    def test_an_overridden_list_replaces_the_engine_list(self) -> None:
        self.override('critiques = ["copywriter", "director"]\n')
        self.assertEqual(self.preset()["critiques"], ["copywriter", "director"])

    def test_a_brand_pack_model_is_accepted_as_the_default_model(self) -> None:
        self.override('model = "card"\n')
        self.assertEqual(self.preset()["model"], "card")

    def test_an_unknown_field_stops_with_a_config_error_naming_it(self) -> None:
        self.override('metric = "shares"\nmetrics = "shares"\n')
        done = self.reelforge("info", "--json")
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(done.stdout, "")
        self.assertEqual(
            done.stderr,
            f"{self.brand_file}: preset.metrics is not a field of the Page Type Preset a brand "
            "pack overrides, which are model, formats, critiques, copy_rules, metric\n",
        )

    def test_the_fields_init_reads_are_unknown_to_the_override(self) -> None:
        # init resolves the preset before the brand pack exists: overriding them does nothing.
        pack = self.brand_file.read_text()
        for table, key in {
            'description = "Jokes."\n': "description",
            'post_type = "joke"\n': "post_type",
        }.items():
            with self.subTest(key=key):
                self.brand_file.write_text(pack)
                self.override(table)
                done = self.reelforge("info", "--json")
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(done.stdout, "")
                self.assertEqual(
                    done.stderr,
                    f"{self.brand_file}: preset.{key} is not a field of the Page Type Preset a "
                    "brand pack overrides, which are model, formats, critiques, copy_rules, "
                    "metric\n",
                )

    def test_a_value_of_the_wrong_kind_stops_with_a_config_error_naming_the_field(self) -> None:
        pack = self.brand_file.read_text()
        formats = "preset.formats is a list without repeats among reel, carousel, image"
        wrong = {
            "metric = 3\n": "preset.metric is a non-empty string",
            'critiques = "copywriter"\n': "preset.critiques is a list of non-empty strings",
            'copy_rules = ["Short.", ""]\n': "preset.copy_rules is a list of non-empty strings",
            'formats = ["reel", "story"]\n': formats,
            'formats = ["reel", "reel"]\n': formats,
            "formats = []\n": formats,
        }
        for table, reason in wrong.items():
            with self.subTest(table=table):
                self.brand_file.write_text(pack)
                self.override(table)
                done = self.reelforge("info", "--json")
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(done.stderr, f"{self.brand_file}: {reason}\n")

    def test_a_preset_that_is_not_a_table_stops_with_a_config_error(self) -> None:
        pack = self.brand_file.read_text()
        self.brand_file.write_text('preset = "meme"\n\n' + pack)
        done = self.reelforge("info", "--json")
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(
            done.stderr,
            f"{self.brand_file}: preset is a table of the Page Type Preset fields to override\n",
        )


class PresetModelTest(Project):
    """The model of a post without `format`: the default model of the brand pack
    (`[models].default`) when it has one, else the model of the resolved preset."""

    def model_without_format(self) -> str:
        work_in(self, self.root)
        brand.current.cache_clear()
        self.addCleanup(brand.current.cache_clear)
        return models.model_of({"name": "A post"}).name

    def test_without_a_brand_pack_default_a_post_takes_the_model_of_the_preset(self) -> None:
        done = self.reelforge("init", "--language", "en", "--name", "X", "--page-type", "meme")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.model_without_format(), "meme")

    def test_an_overridden_preset_model_steers_a_post_without_format(self) -> None:
        self.assertEqual(self.init_example().returncode, 0)
        pack = self.root / "brand/brand.toml"
        pack.write_text(pack.read_text() + '\n[preset]\nmodel = "promo"\n')
        self.assertEqual(self.model_without_format(), "promo")

    def test_the_old_italian_name_of_the_explainer_model_says_its_new_name(self) -> None:
        self.assertEqual(self.init_example().returncode, 0)
        pack = self.root / "brand/brand.toml"
        pack.write_text(pack.read_text() + '\n[preset]\nmodel = "spiegazione"\n')
        with self.assertRaises(SystemExit) as stop:
            self.model_without_format()
        self.assertIn("«spiegazione» is now «explainer»", str(stop.exception.code))
