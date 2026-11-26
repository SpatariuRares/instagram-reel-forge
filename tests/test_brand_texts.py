"""The text side of the brand pack: the `[texts]` table of brand.toml gives the hashtags, the
caption closing, the emoji, the phrases to avoid and the voice, and can add rules of its own. The
tests use a fake brand pack, with none of the project's texts: the engine must not add any of its
own. The caption is composed by the post's model (here the card model of the test brand pack)."""

import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from reelforge import brand, brand_texts, content, rules
from reelforge.brand_texts import BrandError
from reelforge.texts import EMOJI

from .examples import FAKE_TOML, importable, write_fake_brand, write_post

# The fake brand pack: a recipe page, nothing of the test brand pack.
FAKE = """\
[texts]
hashtags = ["#ricette", "#cucinadicasa"]
closing = "Una ricetta al giorno: seguici!"
emoji = true
avoid = ["il libro esce domani"]
voice = "voce.md"
"""
# What the engine must never write on its own: it belongs to the test brand pack (and to the
# first project that used the engine).
PROJECT_TEXTS = ("#forgia", "#reel", "un post di prova del motore", "#auxio", "auxio.it")


def fake_pack(folder: Path, toml: str = FAKE, rules_code: str | None = None) -> Path:
    """A fake brand pack in `folder`: brand.toml, the voice and, if given, the rules module
    (importable as `fakerules`)."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "brand.toml").write_text(toml)
    (folder / "voce.md").write_text("Del tu, corto.\n")
    if rules_code is not None:
        (folder / "fakerules.py").write_text(textwrap.dedent(rules_code))
    return folder


class FakePackTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.content = self.tmp / "content"
        write_post(self.content, "00000000001")

    def use(self, toml: str = FAKE, rules_code: str | None = None) -> None:
        """The engine uses the fake brand pack instead of the project's one."""
        pack = brand_texts.load(fake_pack(self.tmp / "brand", toml, rules_code))
        self.enterContext(mock.patch.object(brand_texts, "project", return_value=pack))

    def caption(self) -> str:
        return content.composed("00000000001", self.content)["caption"]

    def test_the_caption_ends_with_the_closing_and_hashtags_of_the_pack(self) -> None:
        self.use()
        caption = self.caption()
        self.assertTrue(
            caption.endswith("Una ricetta al giorno: seguici!\n\n#ricette #cucinadicasa"), caption
        )
        for text in PROJECT_TEXTS:
            self.assertNotIn(text, caption.lower())

    def test_a_phrase_to_avoid_stops_the_caption(self) -> None:
        self.use()
        problems = rules.caption_problems("Pasta e ceci. Il libro esce domani!")
        self.assertEqual(len(problems), 1)
        self.assertIn("«il libro esce domani»", problems[0])
        self.assertEqual(rules.caption_problems("La mappa arriva presto"), [])

    def test_without_emoji_the_caption_has_none(self) -> None:
        self.use(FAKE.replace("emoji = true", "emoji = false"))
        caption = self.caption()
        self.assertEqual(EMOJI.findall(caption), [])
        self.assertIn("\n\nlumen.example\n\n", caption)
        problems = rules.caption_problems("Pasta e ceci 🍝")
        self.assertEqual(len(problems), 1)
        self.assertIn("emoji", problems[0])

    def test_a_rule_of_the_pack_changes_the_hashtags_and_checks_the_caption(self) -> None:
        """The extension point: a brand pack module with `hashtags` and `caption_problems`,
        which receive the post's facts."""
        code = """\
            def hashtags(facts, hashtags):
                return [*hashtags, "#vegano"] if facts.get("vegan") else hashtags

            def caption_problems(caption, facts):
                return ["niente carne"] if facts.get("vegan") and "carne" in caption else []
            """
        self.enterContext(mock.patch.object(sys, "path", [str(self.tmp / "brand"), *sys.path]))
        self.addCleanup(sys.modules.pop, "fakerules", None)
        self.use(FAKE + 'rules = ["fakerules"]\n', code)
        self.assertTrue(self.caption().endswith("#ricette #cucinadicasa"))
        facts = self.content / "00000000001" / "facts.json"
        facts.write_text(json.dumps(json.loads(facts.read_text()) | {"vegan": True}))
        self.assertTrue(self.caption().endswith("#ricette #cucinadicasa #vegano"))
        self.assertEqual(rules.caption_problems("Pasta e ceci", {"vegan": True}), [])
        self.assertEqual(rules.caption_problems("Pasta e carne", {"vegan": True}), ["niente carne"])
        self.assertEqual(rules.caption_problems("Pasta e carne"), [])


class LoadTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def error(self, toml: str) -> str:
        with self.assertRaises(BrandError) as raised:
            brand_texts.load(fake_pack(self.tmp, toml))
        return str(raised.exception)

    def test_the_pack_reads_its_texts(self) -> None:
        pack = brand_texts.load(fake_pack(self.tmp))
        self.assertEqual(pack.hashtags, ("#ricette", "#cucinadicasa"))
        self.assertEqual(pack.closing, "Una ricetta al giorno: seguici!")
        self.assertTrue(pack.emoji)
        self.assertEqual(pack.avoid, ("il libro esce domani",))
        self.assertEqual(pack.voice, self.tmp / "voce.md")
        self.assertEqual(pack.rules, ())

    def test_a_missing_file_or_field_stops_with_its_name(self) -> None:
        with self.assertRaises(BrandError) as raised:
            brand_texts.load(self.tmp / "nessuno")
        self.assertIn("brand.toml", str(raised.exception))
        self.assertIn("texts.closing", self.error(FAKE.replace('closing = "Una', 'x = "Una')))
        self.assertIn("texts.hashtags", self.error(FAKE.replace('"#ricette"', '"ricette"')))
        self.assertIn("texts.emoji", self.error(FAKE.replace("emoji = true", 'emoji = "sì"')))
        self.assertIn("texts.voice", self.error(FAKE.replace("voce.md", "manca.md")))

    def test_a_rule_module_that_does_not_load_stops_with_its_name(self) -> None:
        self.assertIn("nessunmodulo", self.error(FAKE + 'rules = ["nessunmodulo"]\n'))

    def test_a_rule_module_that_cannot_be_imported_reads_like_the_cover_art_one(self) -> None:
        """The same message whichever key fails: the module, the original error, the folders
        searched (python_path first) and the hint, for texts.rules as for cover.art."""
        modules = self.tmp / "moduli"
        importable(self, modules, "nessunmodulo")
        importable(self, modules, "regole_rotte", "import dipendenza_che_manca\n")
        root = self.tmp / "progetto"
        art = write_fake_brand(root)
        for name in ("nessunmodulo", "regole_rotte"):
            with self.subTest(name):
                rules_error = self.error(FAKE + f'rules = ["{name}"]\n')
                (art / "brand.toml").write_text(FAKE_TOML + f'[cover]\nart = "{name}"\n')
                with self.assertRaises(brand.BrandError) as raised:
                    brand.load(art, root)
                art_error = str(raised.exception)
                self.assertEqual(
                    rules_error.partition(" texts.rules is ")[2],
                    art_error.partition(" cover.art is ")[2],
                )
                self.assertIn(f"folders searched: {modules}, ", rules_error)

    def test_an_error_raised_inside_a_rule_module_still_shows(self) -> None:
        importable(
            self, self.tmp / "moduli", "regole_guaste", 'raise RuntimeError("la regola si rompe")\n'
        )
        with self.assertRaisesRegex(RuntimeError, "la regola si rompe"):
            brand_texts.load(fake_pack(self.tmp, FAKE + 'rules = ["regole_guaste"]\n'))


if __name__ == "__main__":
    unittest.main()
