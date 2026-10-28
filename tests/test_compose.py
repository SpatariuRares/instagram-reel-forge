"""I testi del post nei modelli HTML: slide della spiegazione, scene del reel, carosello."""

import tempfile
import unittest
from pathlib import Path

from auxio_social import compose, content, paths, rules

from .examples import FIGURE, startup

# Il copy.json di una spiegazione, per quanto dura la sua copertina (content.first_scene).
EXPLAINER_COPY = {"format": content.EXPLAINER}


class ExplainTest(unittest.TestCase):
    def test_each_slide_of_copy_becomes_a_numbered_slide(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            index = project / "index.html"
            index.write_text((paths.TEMPLATES / content.EXPLAINER / "index.html").read_text())
            compose.explain(
                project,
                [
                    {
                        "tag": "Cos'è",
                        "title": "Un bollino",
                        "text": "Una legge & un registro.",
                        "pose": "spiega",
                    },
                    {
                        "tag": "Regole",
                        "title": "Tutte",
                        "items": [["✅", "Nata da <5 anni"]],
                        "pose": "indica",
                    },
                ],
            )
            source = index.read_text()
        # Copertina, le due slide e la chiusura: quattro secondi, numerati da 1/4 a 4/4.
        self.assertEqual(compose.ROOT_DURATION.search(source)[2], "4")
        for n in range(1, 5):
            self.assertIn(f'class="count">{n}/4<', source)
        self.assertEqual(
            [m[0].split('data-start="')[1] for m in compose.SECTION_START.finditer(source)],
            ['0"', '1"', '2"', '3"'],
        )
        self.assertIn('<p class="card">Una legge &amp; un registro.</p>', source)
        self.assertIn('<span class="bullet">✅</span><span>Nata da &lt;5 anni</span>', source)
        self.assertIn("slide--ink", source)
        # La seconda slide a sinistra, con la sua posa.
        self.assertIn('class="stage stage--left"', source)
        self.assertIn('src="assets/presenter/indica.png"', source)
        self.assertNotIn("Un pezzo dell'azienda", source)

    def test_a_slide_with_a_value_shows_the_figure_and_its_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            index = project / "index.html"
            index.write_text((paths.TEMPLATES / content.EXPLAINER / "index.html").read_text())
            compose.explain(project, [dict(FIGURE)])
            source = index.read_text()
        self.assertIn('<p class="figure display">1.200</p>', source)
        self.assertIn('<p class="figure-label">startup in Italia</p>', source)
        self.assertIn('<p class="source">Fonte: registro.example</p>', source)


class IllustrationTest(unittest.TestCase):
    """Un'illustrazione al posto del testo: nella card, con la didascalia se c'è, nel carosello e
    nel reel."""

    SLIDES = [
        {
            "tag": "Il taglio",
            "title": "A pezzi",
            "image": "forbici.png",
            "caption": "Tagliata & ridotta",
            "pose": "pensa",
        },
        {"tag": "Poi", "title": "Senza", "image": "carta.webp", "pose": "spiega"},
    ]

    def composed(self, kind: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            index = project / "index.html"
            index.write_text((paths.TEMPLATES / kind / "index.html").read_text())
            if kind == content.EXPLAINER:
                compose.explain(project, self.SLIDES)
            else:
                compose.explain_reel(project, self.SLIDES, content.first_scene(EXPLAINER_COPY))
            return index.read_text()

    def test_both_templates_show_the_drawing_in_the_card(self) -> None:
        for kind in content.EXPLAINERS:
            with self.subTest(kind):
                source = self.composed(kind)
                self.assertIn(
                    '<figure class="card illustration-card">'
                    '<img class="illustration" src="assets/illustrations/forbici.png" alt="">'
                    '<figcaption class="illustration-caption">Tagliata &amp; ridotta</figcaption>'
                    "</figure>",
                    source,
                )
                self.assertIn(
                    '<figure class="card illustration-card">'
                    '<img class="illustration" src="assets/illustrations/carta.webp" alt="">'
                    "</figure>",
                    source,
                )
                self.assertNotIn("Un pezzo dell'azienda", source)


class BustTest(unittest.TestCase):
    """Un'espressione a mezzo busto: sotto la card nel carosello, appoggiata al fondo nel reel."""

    SLIDES = [
        {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "sorpresa"},
        {"tag": "Chi", "title": "Tutte", "text": "Le nuove.", "pose": "spiega"},
        {"tag": "Poi", "title": "Dopo", "text": "Si vede.", "pose": "boh"},
    ]

    def composed(self, kind: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            index = project / "index.html"
            index.write_text((paths.TEMPLATES / kind / "index.html").read_text())
            if kind == content.EXPLAINER:
                compose.explain(project, self.SLIDES)
            else:
                compose.explain_reel(project, self.SLIDES, content.first_scene(EXPLAINER_COPY))
            return index.read_text()

    def test_the_carousel_puts_the_bust_under_the_card(self) -> None:
        source = self.composed(content.EXPLAINER)
        self.assertEqual(source.count('class="stage stage--bust"'), 2)
        self.assertIn('class="stage stage--left"', source)
        self.assertIn('src="assets/presenter/sorpresa.png"', source)

    def test_the_reel_rests_the_bust_on_the_bottom(self) -> None:
        source = self.composed(content.EXPLAINER_REEL)
        self.assertEqual(source.count('class="presenter presenter--bust"'), 2)
        self.assertIn('class="presenter presenter--left"', source)
        self.assertIn('src="assets/presenter/boh.png"', source)


class ExplainReelTest(unittest.TestCase):
    def test_each_slide_becomes_a_scene_as_long_as_it_takes_to_read(self) -> None:
        short = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        long = {
            "tag": "Regole",
            "title": "Tutte queste",
            "items": [["✅", "Società di capitali piccola o media"]] * 8,
            "pose": "indica",
        }
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            index = project / "index.html"
            index.write_text((paths.TEMPLATES / content.EXPLAINER_REEL / "index.html").read_text())
            total = compose.explain_reel(
                project, [short, long], content.first_scene(EXPLAINER_COPY)
            )
            source = index.read_text()
        # Copertina 3 s, la slide breve 4 (il minimo), quella lunga 9 (il massimo), chiusura 3.
        self.assertEqual(total, 19)
        self.assertIn(
            'id="root" data-composition-id="main" data-start="0" data-duration="19"', source
        )
        self.assertIn('data-start="3" data-duration="4"', source)
        self.assertIn('data-start="7" data-duration="9"', source)
        self.assertRegex(source, r'id="end"[^>]*data-start="16"')
        self.assertRegex(source, r'id="bgm"[^>]*data-duration="19"')
        # Un taglio all'inizio di ogni scena e della chiusura, ognuno col suo fruscio.
        for n, change in enumerate((3, 7, 16), start=1):
            self.assertIn(f'id="whoosh-{n}" class="clip" data-start="{change - 0.25:g}"', source)
        self.assertIn('class="presenter presenter--left"', source)
        self.assertIn('src="assets/presenter/indica.png"', source)
        self.assertNotIn("Un pezzo dell'azienda", source)


class FitReelTest(unittest.TestCase):
    def fitted(self, hook: str, who: str) -> tuple[float, str]:
        """Il reel di una startup col gancio `hook` di copy.json, lungo quanto dice `first_scene`
        (lo stesso con cui `queue` sceglie la copertina), e il «Chi è» `who`."""
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            index = project / "index.html"
            index.write_text((paths.TEMPLATES / "reel" / "index.html").read_text())
            total = compose.fit_reel(project, content.first_scene({"hook": hook}), who)
            return total, index.read_text()

    def test_short_texts_shorten_their_scenes_and_move_the_rest_earlier(self) -> None:
        # Gancio di 7 parole: 3 s. Nome e cosa fa, 16 parole: 5,6 s invece dei 6,5 del modello.
        total, source = self.fitted(
            "Una giacca fatta di polvere di marmo?",
            "Officine Lumen fa lampade che si accendono da sole quando entri e si spengono "
            "quando esci",
        )
        self.assertEqual(total, 13.1)
        self.assertIn(
            'id="root" data-composition-id="main" data-start="0" data-duration="13.1"', source
        )
        self.assertRegex(source, r'id="s1"[^>]*data-start="0" data-duration="3"')
        self.assertRegex(source, r'id="s2"[^>]*data-start="3" data-duration="5.6"')
        self.assertRegex(source, r'id="s3"[^>]*data-start="8.6" data-duration="2"')
        self.assertRegex(source, r'id="w1"[^>]*data-start="2.75"')
        self.assertRegex(source, r'id="w2"[^>]*data-start="8.35"')
        self.assertRegex(source, r'id="sfx-place"[^>]*data-start="1.35"')
        # La posa a metà tra la card e il timbro: 3 + 5,6 / 2 - 0,45.
        self.assertRegex(source, r'id="sfx-pose"[^>]*data-start="5.35"')
        self.assertRegex(source, r'id="sfx-wipe-3"[^>]*data-start="10.35"')
        self.assertRegex(source, r'id="bgm"[^>]*data-duration="13.1"')
        self.assertIn("const S2 = 3;", source)
        self.assertIn("const WHO = 5.6;", source)

    def test_long_texts_lengthen_their_scenes(self) -> None:
        # Gancio di 11 parole: 4 s, come il modello. Nome e cosa fa, 22 parole: 7,3 s.
        total, source = self.fitted(
            "Una panchina con il robot delle pulizie? Succede proprio a Roma.",
            "Officine Lumen fa lampade che si accendono da sole quando entri nella stanza e "
            "si spengono piano quando esci senza toccare niente",
        )
        self.assertEqual(total, 15.8)
        self.assertRegex(source, r'id="s2"[^>]*data-start="4" data-duration="7.3"')
        self.assertRegex(source, r'id="s3"[^>]*data-start="11.3" data-duration="2"')
        self.assertRegex(source, r'id="sfx-wipe-3"[^>]*data-start="13.05"')
        self.assertIn("const S2 = 4;", source)
        self.assertIn("const WHO = 7.3;", source)

    def test_the_emoji_of_the_hook_do_not_lengthen_its_scene(self) -> None:
        # 10 parole e l'emoji: 3,9 s, come senza l'emoji.
        _, source = self.fitted(
            "Una panchina con il robot delle pulizie? Succede a Roma. 🤖", "Officine Lumen"
        )
        self.assertIn("const S2 = 3.9;", source)


class ComposeTest(unittest.TestCase):
    def test_the_slides_follow_copy_with_their_texts_and_backgrounds(self) -> None:
        slides = rules.slides_of(
            startup(
                {"kind": "gancio"},
                {"kind": "domanda", "question": "Luce & ombra?"},
                {"kind": "chi"},
                {
                    "kind": "lista",
                    "title": "Perché",
                    "items": [
                        ["💡", "Si accende <da sola>"],
                        ["🔋", "Dura"],
                        ["🌍", "In 12 paesi"],
                    ],
                },
                {"kind": "sito"},
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "index.html").write_text((paths.TEMPLATES / "post/index.html").read_text())
            compose.compose(project, slides, [])
            source = (project / "index.html").read_text()
        self.assertEqual(compose.ROOT_DURATION.search(source)[2], "5")
        for n in range(1, 6):
            self.assertIn(f'class="count">{n}/5<', source)
        order = [
            source.index(marker) for marker in ('id="gancio"', "Luce &amp; ombra?", 'id="chi"')
        ]
        self.assertEqual(order, sorted(order))
        self.assertIn("<span>Si accende &lt;da sola&gt;</span>", source)
        # L'etichetta che copy.json non scrive resta quella del modello.
        self.assertIn("In breve", source)
        for absent in ("kind:numero", "kind:fatto", "kind:foto", "kind:dove", "Perché piace"):
            self.assertNotIn(absent, source)


if __name__ == "__main__":
    unittest.main()
