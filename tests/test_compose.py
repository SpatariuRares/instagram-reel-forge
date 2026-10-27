"""I testi del post nei modelli HTML: slide della spiegazione, scene del reel, carosello."""

import tempfile
import unittest
from pathlib import Path

from auxio_social import compose, content, paths, rules

from .examples import FIGURE, startup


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
            total = compose.explain_reel(project, [short, long])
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
