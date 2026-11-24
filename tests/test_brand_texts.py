"""La parte testuale del brand pack (#405): la tabella `[texts]` di brand.toml dà hashtag, chiusura
della didascalia, emoji, frasi da evitare e voce, e può aggiungere regole sue. I test usano un
brand pack finto, senza nessun testo del progetto: il motore non ne deve aggiungere di suoi. La
didascalia la compone il modello del post (qui la scheda del brand pack di prova)."""

import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from reelforge import brand_texts, content, rules
from reelforge.brand_texts import BrandError
from reelforge.texts import EMOJI

from .examples import write_post

# Il brand pack finto: una pagina di ricette, niente del brand pack di prova.
FAKE = """\
[texts]
hashtags = ["#ricette", "#cucinadicasa"]
closing = "Una ricetta al giorno: seguici!"
emoji = true
avoid = ["il libro esce domani"]
voice = "voce.md"
"""
# Quello che il motore non deve mai scrivere da solo: è del brand pack di prova (e di Auxio).
PROJECT_TEXTS = ("#forgia", "#reel", "un post di prova del motore", "#auxio", "auxio.it")


def fake_pack(folder: Path, toml: str = FAKE, rules_code: str | None = None) -> Path:
    """Un brand pack finto in `folder`: brand.toml, la voce e, se c'è, il modulo delle regole
    (importabile come `fakerules`)."""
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
        """Il motore usa il brand pack finto al posto di quello del progetto."""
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
        """Il punto di estensione: un modulo del brand pack con `hashtags` e `caption_problems`,
        che ricevono i fatti del post."""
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


if __name__ == "__main__":
    unittest.main()
