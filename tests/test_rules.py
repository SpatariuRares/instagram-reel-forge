"""The rules that are not about one model: the slide backgrounds and the caption."""

import unittest

from reelforge import rules


class SlideThemesTest(unittest.TestCase):
    """The slide backgrounds of a brand pack model (the test profile post): rules.slide_themes."""

    def test_a_free_slide_takes_a_background_unlike_its_neighbours(self) -> None:
        slides = [
            {"kind": "number"},
            {"kind": "who"},
            {"kind": "question"},
            {"kind": "photo"},
            {"kind": "list"},
        ]
        themes = rules.slide_themes(slides)
        # The fixed backgrounds of the blocks stay; the others change from one slide to the next.
        self.assertEqual((themes[1], themes[3]), ("chiaro", "nero"))
        for before, after in zip(themes, themes[1:], strict=False):
            self.assertNotEqual(before, after, themes)

    def test_a_background_written_in_copy_wins(self) -> None:
        slides = [{"kind": "number", "theme": "tenue"}, {"kind": "question"}]
        self.assertEqual(rules.slide_themes(slides)[0], "tenue")


class CaptionProblemsTest(unittest.TestCase):
    def test_a_phrase_to_avoid_of_the_brand_pack_is_refused(self) -> None:
        caption = "Un post al giorno: seguici! Frase da non dire, in maiuscolo o no"
        problems = rules.caption_problems(caption)
        self.assertEqual(len(problems), 1)
        self.assertIn("«frase da non dire»", problems[0])


if __name__ == "__main__":
    unittest.main()
