"""The slide rules: the post catalogue and the explainers."""

import unittest

from reelforge import rules
from reelforge.blocks import point

from .examples import FACTS, FIGURE


class ExplainerProblemsTest(unittest.TestCase):
    def test_a_figure_from_the_research_passes(self) -> None:
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        self.assertEqual(rules.explainer_problems([FIGURE, text], FACTS, 40), [])

    def test_two_facts_from_the_same_page_both_count(self) -> None:
        # Two facts on the same URL: the figure of the first is not lost behind the second.
        later = {"url": FACTS[0]["url"], "fact": "Un altro fatto della stessa pagina."}
        self.assertEqual(rules.explainer_problems([FIGURE], [*FACTS, later], 40), [])

    def test_each_rule_names_its_slide(self) -> None:
        slides = [
            dict(FIGURE, value="1.300"),
            dict(FIGURE, source="https://altro.example/"),
            {"tag": "Novità 2025", "title": "Dal 2025", "text": "Cambia.", "pose": "spiega"},
            {"tag": "Due", "title": "Due contenuti", "text": "Uno.", "items": [], "pose": "ciao"},
            {"tag": "Lunga", "title": "Troppe parole", "text": "parola " * 60, "pose": "pensa"},
            {"tag": "Lunga", "title": "Di nuovo", "text": "Breve.", "pose": "pensa"},
        ]
        self.assertEqual(
            rules.explainer_problems(slides, FACTS, 40),
            [
                "slide 1 (Quante sono): 1.300 is not in the research facts",
                "slide 2 (Quante sono): the source is not among the research facts in facts.json",
                "slide 3 (Dal 2025): 2025, 2025 is not in the research facts",
                "slide 4 (Due contenuti): a single content among text, items, value and image "
                "missing",
                "slide 5 (Troppe parole): in the reel it cannot be read in 9 seconds",
                "slide 6 (Di nuovo): the same pose as the slide before",
            ],
        )

    def test_an_expression_is_a_pose_like_the_others(self) -> None:
        def text(pose: str, title: str) -> dict:
            return {"tag": "Cos'è", "title": title, "text": "Una legge.", "pose": pose}

        self.assertEqual(
            rules.explainer_problems(
                [text("sorpresa", "Uno"), text("spiega", "Due"), text("sorpresa", "Tre")], FACTS, 40
            ),
            [],
        )
        self.assertEqual(
            rules.explainer_problems(
                [text("sorpresa", "Uno"), text("sorpresa", "Due"), text("salta", "Tre")], FACTS, 40
            ),
            [
                "slide 2 (Due): the same pose as the slide before",
                "slide 3 (Tre): «salta» is neither a pose nor an expression",
            ],
        )

    def test_an_illustration_is_a_content_like_the_others(self) -> None:
        drawing = {"tag": "Il taglio", "title": "A pezzi", "image": "forbici.png", "pose": "pensa"}
        captioned = dict(drawing, caption="La bandiera tagliata a strisce", pose="spiega")
        self.assertEqual(rules.explainer_problems([drawing, captioned], FACTS, 40), [])
        self.assertEqual(
            rules.explainer_problems(
                [
                    dict(drawing, image="../segreti.png", title="Fuori"),
                    dict(drawing, image="forbici.gif", title="Formato", pose="spiega"),
                    dict(drawing, caption="parola " * 13, title="Lunga"),
                    dict(drawing, text="E un testo.", title="Due", pose="spiega"),
                    dict(drawing, caption="Ne restano 1.300", title="Cifra"),
                ],
                FACTS,
                40,
            ),
            [
                "slide 1 (Fuori): «image» is the name of a file in the post folder",
                "slide 2 (Formato): «image» is a PNG, a JPEG or a WebP",
                "slide 3 (Lunga): «caption» over 12 words",
                "slide 4 (Due): a single content among text, items, value and image missing",
                "slide 5 (Cifra): 1.300 is not in the research facts",
            ],
        )

    def test_a_slide_shows_the_presenter_once(self) -> None:
        meme = {"tag": "In breve", "title": "Il piano", "image": "meme.png", "pose": "pensa"}
        alone = {"tag": "In breve", "title": "Il piano", "image": "meme.png", "presenter": False}
        self.assertEqual(
            rules.explainer_problems(
                [
                    dict(meme, image_has_presenter=True),
                    dict(alone, image_has_presenter=True, title="Da sola"),
                    dict(alone, title="Senza posa"),
                    dict(meme, title="Lato", side="sopra", pose="spiega"),
                    dict(meme, title="Sì o no", presenter="no", pose="indica"),
                    {
                        "tag": "Cos'è",
                        "title": "Testo",
                        "text": "Una legge.",
                        "image_has_presenter": True,
                    },
                ],
                FACTS,
                60,
            ),
            [
                "slide 1 (Il piano): the presenter is already in the image and a slide shows her "
                'only once: write "presenter": false',
                "slide 4 (Lato): «side» is destra or sinistra",
                "slide 5 (Sì o no): «presenter» is true or false",
                "slide 6 (Testo): pose missing",
            ],
        )
        self.assertEqual(
            point.presenter_problems(
                {"text": "Una legge.", "image_has_presenter": True}, "slide 1"
            ),
            ["slide 1: «image_has_presenter» only works with «image»"],
        )

    def test_an_image_slide_is_only_its_picture_and_its_title(self) -> None:
        meme = {"kind": "image", "image": "meme.png", "title": "EU Inc, il piano"}
        self.assertEqual(
            rules.explainer_problems([dict(meme, image_has_presenter=True), FIGURE], FACTS, 40), []
        )
        self.assertEqual(
            rules.explainer_problems(
                [
                    dict(meme, title="Un titolo troppo lungo per davvero"),
                    dict(meme, title="Lunghissimissimissimo"),
                    dict(meme, title="Senza posa", pose="pensa", text="E un testo."),
                    dict(meme, title="Fuori", image="../meme.png"),
                    dict(meme, title="Nel 2025"),
                    {"kind": "image", "title": "Vuota"},
                    dict(meme, kind="meme", title="Meme"),
                ],
                FACTS,
                60,
            ),
            [
                "slide 1 (Un titolo troppo lungo per davvero): «title» over 5 words",
                "slide 1 (Un titolo troppo lungo per davvero): «title» over 20 characters, "
                "it does not fit a line",
                "slide 2 (Lunghissimissimissimo): «title» over 20 characters, it does not fit a "
                "line",
                "slide 3 (Senza posa): «image» shows only the image and the title, without "
                "pose, text",
                "slide 4 (Fuori): «image» is the name of a file in the post folder",
                "slide 5 (Nel 2025): 2025 is not in the research facts",
                "slide 6 (Vuota): image missing",
                "slide 7 (Meme): unknown kind «meme», they are point, image",
            ],
        )

    def test_an_old_italian_kind_says_its_new_name(self) -> None:
        old = dict(FIGURE, kind="punto")
        [problem] = rules.explainer_problems([old], FACTS, 40)
        self.assertIn("unknown kind «punto»: «punto» is now «point»", problem)

    def test_the_caption_of_an_illustration_takes_reading_time(self) -> None:
        drawing = {"tag": "Il taglio", "title": "A pezzi", "image": "forbici.png", "pose": "pensa"}
        # One second to enter, then 6 words a second: title and caption, 2 + 28 words.
        self.assertEqual(point.reading_seconds(dict(drawing, caption="parola " * 28)), 6)

    def test_the_reel_stays_within_the_chosen_length(self) -> None:
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        slides = [FIGURE, text, dict(FIGURE, pose="pensa")]
        # Cover 3, three scenes of 4 (the minimum), closing 3: 18 seconds.
        self.assertEqual(rules.reel_seconds(slides), 18)
        self.assertEqual(rules.explainer_problems(slides, FACTS, 18), [])
        self.assertEqual(
            rules.explainer_problems(slides, FACTS, 15),
            [
                "the reel lasts 18 seconds, more than the 15 of reel_seconds: "
                "shorten the texts or remove a slide"
            ],
        )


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
