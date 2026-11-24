"""Le regole delle slide: il catalogo del post e le spiegazioni."""

import unittest

from auxio import startup as startup_model
from auxio_social import rules
from blocks import punto

from .examples import FACTS, FIGURE, startup


class ExplainerProblemsTest(unittest.TestCase):
    def test_a_figure_from_the_research_passes(self) -> None:
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        self.assertEqual(rules.explainer_problems([FIGURE, text], FACTS, 40), [])

    def test_two_facts_from_the_same_page_both_count(self) -> None:
        # Due fatti sulla stessa URL: la cifra del primo non si perde dietro il secondo.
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
                "slide 1 (Quante sono): 1.300 non è nei fatti della ricerca",
                "slide 2 (Quante sono): la fonte non è tra i fatti di research in facts.json",
                "slide 3 (Dal 2025): 2025, 2025 non è nei fatti della ricerca",
                "slide 4 (Due contenuti): manca un contenuto solo tra text, items, value e image",
                "slide 5 (Troppe parole): nel reel non si legge in 9 secondi",
                "slide 6 (Di nuovo): la stessa posa della slide prima",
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
                "slide 2 (Due): la stessa posa della slide prima",
                "slide 3 (Tre): «salta» non è una posa né un'espressione",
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
                "slide 1 (Fuori): «image» è il nome di un file nella cartella del post",
                "slide 2 (Formato): «image» è un PNG, un JPEG o un WebP",
                "slide 3 (Lunga): «caption» oltre 12 parole",
                "slide 4 (Due): manca un contenuto solo tra text, items, value e image",
                "slide 5 (Cifra): 1.300 non è nei fatti della ricerca",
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
                "slide 1 (Il piano): la presentatrice è già nell'immagine e una slide la mostra "
                'una volta sola: scrivi "presenter": false',
                "slide 4 (Lato): «side» è destra o sinistra",
                "slide 5 (Sì o no): «presenter» è true o false",
                "slide 6 (Testo): manca pose",
            ],
        )
        self.assertEqual(
            punto.presenter_problems(
                {"text": "Una legge.", "image_has_presenter": True}, "slide 1"
            ),
            ["slide 1: «image_has_presenter» vale solo con «image»"],
        )

    def test_an_image_slide_is_only_its_picture_and_its_title(self) -> None:
        meme = {"kind": "immagine", "image": "meme.png", "title": "EU Inc, il piano"}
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
                    {"kind": "immagine", "title": "Vuota"},
                    dict(meme, kind="meme", title="Meme"),
                ],
                FACTS,
                60,
            ),
            [
                "slide 1 (Un titolo troppo lungo per davvero): «title» oltre 5 parole",
                "slide 1 (Un titolo troppo lungo per davvero): «title» oltre 20 caratteri, "
                "non sta su una riga",
                "slide 2 (Lunghissimissimissimo): «title» oltre 20 caratteri, non sta su una riga",
                "slide 3 (Senza posa): «immagine» mostra solo l'immagine e il titolo, senza pose, "
                "text",
                "slide 4 (Fuori): «image» è il nome di un file nella cartella del post",
                "slide 5 (Nel 2025): 2025 non è nei fatti della ricerca",
                "slide 6 (Vuota): manca image",
                "slide 7 (Meme): tipo «meme» sconosciuto, sono punto, immagine",
            ],
        )

    def test_the_caption_of_an_illustration_takes_reading_time(self) -> None:
        drawing = {"tag": "Il taglio", "title": "A pezzi", "image": "forbici.png", "pose": "pensa"}
        # Un secondo d'entrata, poi 6 parole al secondo: titolo e didascalia, 2 + 28 parole.
        self.assertEqual(punto.reading_seconds(dict(drawing, caption="parola " * 28)), 6)

    def test_the_reel_stays_within_the_chosen_length(self) -> None:
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        slides = [FIGURE, text, dict(FIGURE, pose="pensa")]
        # Copertina 3, tre scene da 4 (il minimo), chiusura 3: 18 secondi.
        self.assertEqual(rules.reel_seconds(slides), 18)
        self.assertEqual(rules.explainer_problems(slides, FACTS, 18), [])
        self.assertEqual(
            rules.explainer_problems(slides, FACTS, 15),
            [
                "il reel dura 18 secondi, oltre i 15 di reel_seconds: "
                "accorcia i testi o togli una slide"
            ],
        )


class SlidesTest(unittest.TestCase):
    def stop(self, post: dict) -> str:
        with self.assertRaises(SystemExit) as stop:
            startup_model.slides_of(post)
        return str(stop.exception.code)

    def test_without_slides_the_post_keeps_its_four(self) -> None:
        slides = startup_model.slides_of(startup())
        self.assertEqual(
            [(s["kind"], s["theme"]) for s in slides],
            [("gancio", "lime"), ("chi", "chiaro"), ("dove", "nero"), ("sito", "tenue")],
        )

    def test_a_free_slide_takes_a_background_unlike_its_neighbours(self) -> None:
        slides = startup_model.slides_of(
            startup(
                {"kind": "gancio"},
                {
                    "kind": "numero",
                    "value": "3",
                    "label": "sensori",
                    "source": "https://lumen.example/",
                },
                {"kind": "chi"},
                {"kind": "domanda", "question": "Luce che ti segue?"},
                {"kind": "sito"},
            )
        )
        self.assertEqual([s["theme"] for s in slides], ["lime", "nero", "chiaro", "nero", "tenue"])

    def test_a_number_missing_from_its_source_stops_the_build(self) -> None:
        problems = self.stop(
            startup(
                {"kind": "gancio"},
                {
                    "kind": "fatto",
                    "text": "Vendute in 15 paesi.",
                    "source": "https://lumen.example/",
                },
                {"kind": "sito"},
            )
        )
        self.assertIn("slide 2 (fatto): 15 non è nei fatti della ricerca", problems)

    def test_the_rules_of_the_catalogue_stop_the_build(self) -> None:
        problems = self.stop(
            startup(
                {"kind": "chi"},
                {
                    "kind": "numero",
                    "value": "3",
                    "label": "sensori",
                    "source": "https://altro.example/",
                },
                {"kind": "foto", "photo": 1},
                {"kind": "dove"},
                {"kind": "lista", "title": "Tre cose", "items": [["💡", "Luce"]]},
            )
        )
        self.assertIn("la prima slide è «gancio» e l'ultima «sito»", problems)
        self.assertIn("slide 2 (numero): la fonte non è tra i fatti di research", problems)
        self.assertIn("slide 3 (foto): la startup non ha foto nei Dati comunicati", problems)
        self.assertIn("slide 5 (lista): 1 righe, ne servono da 3 a 5", problems)

    def test_two_fixed_backgrounds_side_by_side_stop_the_build(self) -> None:
        problems = self.stop(
            startup(
                {"kind": "gancio"},
                {"kind": "foto", "photo": 1},
                {"kind": "dove"},
                {"kind": "sito"},
                photos=("https://media.example/1.webp",),
            )
        )
        self.assertIn("slide 2 e 3: tutte e due su «nero»", problems)


class CaptionProblemsTest(unittest.TestCase):
    def test_a_caption_announcing_the_map_as_coming_soon_is_refused(self) -> None:
        caption = "Una startup al giorno: seguici! 🗺️ La mappa arriva presto su auxio.it"
        problems = rules.caption_problems(caption)
        self.assertEqual(len(problems), 1)
        self.assertIn("«la mappa arriva presto»", problems[0])


if __name__ == "__main__":
    unittest.main()
