"""The content language (#412): `page.language` of reelforge.toml picks the fixed texts the engine
writes into a post (reelforge/language.py). The test project is in Italian (`"it"`, the language
of its examples); here the same examples, with the same test brand pack, are composed in English
and carry no Italian fixed text."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelforge import config, language, reference

# The fixed texts the Italian table writes into the examples, which an English post never has.
ITALIAN = ("Scorri", "Fonte:", "Chi è", "Nome della startup", "Aggancio, senza emoji", 'lang="it"')


def composed_in(code: str) -> dict[str, str]:
    """The pages of the example projects (one per model and format) composed in `code`."""
    english = replace(config.project(), language=code)
    with (
        mock.patch.object(config, "project", lambda: english),
        tempfile.TemporaryDirectory() as scratch,
    ):
        projects = reference.generate(Path(scratch))
        return {
            page.relative_to(projects).as_posix(): page.read_text()
            for page in sorted(projects.glob("*/*/index.html"))
        }


class TablesTest(unittest.TestCase):
    def test_every_language_has_the_same_texts(self) -> None:
        keys = {code: set(table) for code, table in language.LANGUAGES.items()}
        self.assertIn("it", keys)
        self.assertIn("en", keys)
        for code, found in keys.items():
            with self.subTest(code=code):
                self.assertEqual(found, keys["it"])

    def test_a_placeholder_becomes_the_text_of_the_project_language(self) -> None:
        self.assertEqual(language.code(), "it")
        self.assertEqual(language.localized("<p>{{text:swipe}}</p>"), "<p>Scorri →</p>")
        english = replace(config.project(), language="en")
        with mock.patch.object(config, "project", lambda: english):
            self.assertEqual(language.localized("<p>{{text:swipe}}</p>"), "<p>Swipe →</p>")

    def test_an_unknown_placeholder_names_itself(self) -> None:
        with self.assertRaises(KeyError) as error:
            language.localized("{{text:nothing}}")
        self.assertIn("{{text:nothing}}", str(error.exception))


class EnglishPostTest(unittest.TestCase):
    """The examples of the test brand pack and of the engine, composed in English."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.pages = composed_in("en")

    def test_the_examples_of_every_model_are_composed(self) -> None:
        self.assertEqual(
            sorted(self.pages),
            [
                "scheda/carousel/index.html",
                "scheda/image/index.html",
                "scheda/reel/index.html",
                "spiegazione/carousel/index.html",
                "spiegazione/image/index.html",
                "spiegazione/reel/index.html",
            ],
        )

    def test_the_fixed_texts_are_in_english(self) -> None:
        carousel = self.pages["scheda/carousel/index.html"]
        self.assertIn('<html lang="en"', carousel)
        self.assertIn(">Swipe →</span>", carousel)
        self.assertIn("Source: lumen.example", carousel)
        self.assertIn(">Who they are</span>", carousel)
        self.assertIn("Startup name", carousel)
        figure = self.pages["spiegazione/carousel/index.html"]
        self.assertIn('<p class="source">Source: dati.example</p>', figure)
        self.assertIn("Hook, without emoji", self.pages["spiegazione/reel/index.html"])

    def test_no_italian_fixed_text_is_left(self) -> None:
        for name, page in self.pages.items():
            for text in ITALIAN:
                with self.subTest(page=name, text=text):
                    self.assertNotIn(text, page)

    def test_only_the_fixed_texts_change_with_the_language(self) -> None:
        italian = composed_in("it")
        table = language.LANGUAGES
        for name, page in self.pages.items():
            back = page
            # Longest first: «Chi è» is inside «Etichetta di chi è» only in Italian.
            for key in sorted(table["en"], key=lambda k: -len(table["en"][k])):
                if key == "lang":
                    continue
                back = back.replace(table["en"][key], table["it"][key])
            back = back.replace('lang="en"', 'lang="it"')
            with self.subTest(page=name):
                self.assertEqual(back, italian[name])


if __name__ == "__main__":
    unittest.main()
