"""The brand pack override of the Page Type Preset (#39): the `[preset]` table of brand.toml
changes the fields it names, field by field, and the others keep the engine value. Seen through
`reelforge info --json`, the resolved preset the skills read, and through the config error of a
field the preset does not have."""

import json
import tomllib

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
            "model": "spiegazione",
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
            f"{self.brand_file}: preset.metrics is not a field of the Page Type Preset, which has "
            "description, model, post_type, formats, critiques, copy_rules, metric\n",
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
