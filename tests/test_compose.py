"""Un post nei suoi formati: le slide del carosello e le scene del reel dai blocchi."""

import tempfile
import unittest
from pathlib import Path

from auxio import startup as startup_model
from auxio_social import compose, content, models

from .examples import FIGURE, startup

# Il post composto di una spiegazione e di una startup, coi soli campi che i blocchi leggono.
EXPLAINER_POST = {"format": models.EXPLAINER, "hook_text": "Equity? Zero panico.", "emoji": "📚"}
STARTUP_POST = {
    "name": "Officine Lumen",
    "what": "Lampade che si accendono da sole.",
    "what_key": "",
    "hook_text": "Una giacca fatta di polvere di marmo?",
    "points": [[10.9252, 44.6471]],
}


def carousel(post: dict) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "assets").mkdir()
        compose.carousel(project, post, models.model_of(post).carousel(post))
        return (project / "index.html").read_text()


def reel(post: dict) -> tuple[float, str]:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        model = models.model_of(post)
        total = compose.reel(project, post, model.reel(post), model)
        return total, (project / "index.html").read_text()


def explainer(*slides: dict) -> dict:
    return EXPLAINER_POST | {"slides": list(slides)}


class ExplainTest(unittest.TestCase):
    def test_each_slide_of_copy_becomes_a_numbered_slide(self) -> None:
        source = carousel(
            explainer(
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
            )
        )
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
        # L'aggancio della copertina, dalle variabili.
        self.assertIn('data-var-text="hook_text">Equity? Zero panico.</h1>', source)

    def test_a_slide_with_a_value_shows_the_figure_and_its_source(self) -> None:
        source = carousel(explainer(dict(FIGURE)))
        self.assertIn('<p class="figure display">1.200</p>', source)
        self.assertIn('<p class="figure-label">startup in Italia</p>', source)
        self.assertIn('<p class="source">Fonte: registro.example</p>', source)

    def test_each_block_brings_its_css_once_inside_its_scope(self) -> None:
        text = {"tag": "Cos'è", "title": "Uno", "text": "Una legge.", "pose": "spiega"}
        source = carousel(explainer(text, dict(text, pose="pensa")))
        self.assertEqual(source.count(':where([data-block="punto"]) {'), 1)
        self.assertEqual(source.count('<section data-block="punto"'), 2)
        self.assertNotIn(':where([data-block="numero"])', source)


class IllustrationTest(unittest.TestCase):
    """Un'illustrazione al posto del testo: nella card, con la didascalia se c'è, nel carosello e
    nel reel."""

    POST = explainer(
        {
            "tag": "Il taglio",
            "title": "A pezzi",
            "image": "forbici.png",
            "caption": "Tagliata & ridotta",
            "pose": "pensa",
        },
        {"tag": "Poi", "title": "Senza", "image": "carta.webp", "pose": "spiega"},
    )

    def test_both_formats_show_the_drawing_in_the_card(self) -> None:
        for source in (carousel(self.POST), reel(self.POST)[1]):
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


class ImageTest(unittest.TestCase):
    """Un'immagine a tutta larghezza: come prima slide è la copertina, con l'etichetta del post e
    «Scorri» nel carosello; dentro il post, solo il suo titolo e la sua etichetta."""

    MEME = {"kind": "immagine", "image": "meme.png", "title": "EU Inc, il piano"}
    POST = explainer(
        dict(MEME, image_has_presenter=True),
        {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"},
        {"kind": "immagine", "image": "carta.webp", "title": "Poi"},
    ) | {"tag_hook": "Da sapere & basta"}

    def test_the_cover_is_the_image_instead_of_italy(self) -> None:
        source = carousel(self.POST)
        self.assertNotIn('data-block="copertina"', source)
        self.assertEqual(source.count('<section data-block="immagine"'), 2)
        self.assertIn('src="assets/illustrations/meme.png"', source)
        self.assertIn('src="assets/illustrations/carta.webp"', source)
        self.assertIn('class="title display">EU Inc, il piano</h2>', source)
        # L'etichetta del post nella copertina; «Scorri» solo lì; la slide dopo senza etichetta.
        self.assertIn('class="tag">Da sapere &amp; basta</span>', source)
        self.assertIn('class="tag"></span>', source)
        self.assertEqual(source.count("Scorri →"), 1)
        self.assertNotIn("<!-- cover -->", source)
        self.assertIn('class="slide slide--lime clip"', source)
        for n in range(1, 5):
            self.assertIn(f'class="count">{n}/4<', source)

    def test_the_reel_opens_on_the_image_for_four_seconds(self) -> None:
        total, source = reel(self.POST)
        # L'immagine 4 s, il punto 4, l'immagine dopo 4, la chiusura 3.
        self.assertEqual(total, 15)
        self.assertRegex(source, r'data-block="immagine"[^>]*data-start="0" data-duration="4"')
        self.assertRegex(source, r'data-block="immagine"[^>]*data-start="8" data-duration="4"')
        self.assertNotIn('data-block="copertina"', source)
        self.assertNotIn("Scorri", source)
        self.assertEqual(source.count("blocks.immagine = "), 1)
        self.assertEqual(content.first_scene(self.POST), 4)


class NoPresenterTest(unittest.TestCase):
    """Una slide senza la presentatrice (`"presenter": false`): la card prende tutto il posto."""

    POST = explainer(
        {
            "tag": "In breve",
            "title": "Il piano",
            "image": "meme.png",
            "image_has_presenter": True,
            "presenter": False,
        },
        {"tag": "Poi", "title": "Senza", "text": "Si vede.", "pose": "spiega"},
    )

    def test_both_formats_drop_the_presenter_of_that_slide_only(self) -> None:
        for format, source in (("carousel", carousel(self.POST)), ("reel", reel(self.POST)[1])):
            with self.subTest(format):
                points = source.split('<section data-block="punto"')[1:]
                self.assertNotIn('class="presenter', points[0])
                self.assertIn('src="assets/presenter/spiega.png"', points[1])
                self.assertIn('src="assets/illustrations/meme.png"', points[0])


class BustTest(unittest.TestCase):
    """Un'espressione a mezzo busto: sotto la card nel carosello, appoggiata al fondo nel reel."""

    POST = explainer(
        {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "sorpresa"},
        {"tag": "Chi", "title": "Tutte", "text": "Le nuove.", "pose": "spiega"},
        {"tag": "Poi", "title": "Dopo", "text": "Si vede.", "pose": "boh"},
    )

    def test_the_carousel_puts_the_bust_under_the_card(self) -> None:
        source = carousel(self.POST)
        self.assertEqual(source.count('class="stage stage--bust"'), 2)
        self.assertIn('class="stage stage--left"', source)
        self.assertIn('src="assets/presenter/sorpresa.png"', source)

    def test_the_reel_rests_the_bust_on_the_bottom(self) -> None:
        source = reel(self.POST)[1]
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
        total, source = reel(explainer(short, long))
        # Copertina 3 s, la slide breve 4 (il minimo), quella lunga 9 (il massimo), chiusura 3.
        self.assertEqual(total, 19)
        self.assertEqual(content.first_scene(EXPLAINER_POST), 3)
        self.assertIn(
            'id="root" data-composition-id="main" data-start="0" data-duration="19"', source
        )
        self.assertIn('data-start="3" data-duration="4"', source)
        self.assertIn('data-start="7" data-duration="9"', source)
        self.assertRegex(source, r'id="end"[^>]*data-start="16"')
        self.assertRegex(source, r'id="bgm"[^>]*data-duration="19"[^>]*data-track-index="4"')
        self.assertRegex(source, r'id="sfx-end"[^>]*data-start="16.4"')
        # Un taglio all'inizio di ogni scena e della chiusura, ognuno col suo fruscio.
        for n, change in enumerate((3, 7, 16), start=1):
            self.assertIn(f'id="whoosh-{n}" class="clip" data-start="{change - 0.25:g}"', source)
        self.assertIn('class="presenter presenter--left"', source)
        self.assertIn('src="assets/presenter/indica.png"', source)
        self.assertNotIn("Un pezzo dell'azienda", source)
        # Lo script di ogni blocco, una volta sola.
        self.assertEqual(source.count("blocks.punto = "), 1)


class StartupReelTest(unittest.TestCase):
    def fitted(self, hook: str, who: str) -> tuple[float, str]:
        """Il reel di una startup col gancio `hook` (lungo quanto dice `first_scene`, lo stesso
        con cui `queue` sceglie la copertina) e il «Chi è» `who`."""
        name, _, what = who.partition(" ")
        post = STARTUP_POST | {"hook_text": hook, "name": name, "what": what}
        self.assertEqual(
            compose.CATALOG["gancio"].seconds({}, post), content.first_scene({"hook": hook})
        )
        return reel(post)

    def test_short_texts_shorten_their_scenes_and_move_the_rest_earlier(self) -> None:
        # Gancio di 7 parole: 3 s. Nome e cosa fa, 16 parole: 5,6 s.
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
        self.assertRegex(source, r'class="wipe clip" data-start="2.75"')
        self.assertRegex(source, r'class="wipe clip" data-start="8.35"')
        self.assertRegex(source, r'id="sfx-place"[^>]*data-start="1.35"')
        # La posa a metà tra la card e il timbro: 3 + 5,6 / 2 - 0,45.
        self.assertRegex(source, r'id="sfx-pose"[^>]*data-start="5.35"')
        self.assertRegex(source, r'id="whoosh-3"[^>]*data-start="10.35"[^>]*data-track-index="9"')
        self.assertRegex(source, r'id="bgm"[^>]*data-duration="13.1"')

    def test_long_texts_lengthen_their_scenes(self) -> None:
        # Gancio di 11 parole: 4 s. Nome e cosa fa, 22 parole: 7,3 s.
        total, source = self.fitted(
            "Una panchina con il robot delle pulizie? Succede proprio a Roma.",
            "Officine Lumen fa lampade che si accendono da sole quando entri nella stanza e "
            "si spengono piano quando esci senza toccare niente",
        )
        self.assertEqual(total, 15.8)
        self.assertRegex(source, r'id="s2"[^>]*data-start="4" data-duration="7.3"')
        self.assertRegex(source, r'id="s3"[^>]*data-start="11.3" data-duration="2"')
        self.assertRegex(source, r'id="whoosh-3"[^>]*data-start="13.05"')

    def test_the_emoji_of_the_hook_do_not_lengthen_its_scene(self) -> None:
        # 10 parole e l'emoji: 3,9 s, come senza l'emoji.
        self.assertEqual(
            content.first_scene({"hook": "Una panchina con il robot delle pulizie? A Roma. 🤖"}),
            content.first_scene({"hook": "Una panchina con il robot delle pulizie? A Roma."}),
        )

    def test_the_sounds_follow_the_order_of_their_tracks(self) -> None:
        # HyperFrames li mescola nell'ordine della pagina: un altro ordine cambia l'audio.
        _, source = self.fitted("Una giacca di marmo?", "Officine Lumen fa lampade.")
        sounds = compose.AUDIO.findall(source)
        tracks = [int(compose.TRACK.search(sound)[1]) for sound in sounds]
        self.assertEqual(tracks, sorted(tracks))
        self.assertEqual(tracks, list(range(3, 12)))


class ComposeTest(unittest.TestCase):
    def test_the_slides_follow_copy_with_their_texts_and_backgrounds(self) -> None:
        slides = startup_model.slides_of(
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
        source = carousel(STARTUP_POST | {"slides": slides, "name": "Lumen & co"})
        self.assertEqual(compose.ROOT_DURATION.search(source)[2], "5")
        for n in range(1, 6):
            self.assertIn(f'class="count">{n}/5<', source)
        order = [
            source.index(marker) for marker in ('id="gancio"', "Luce &amp; ombra?", 'id="chi"')
        ]
        self.assertEqual(order, sorted(order))
        self.assertIn("<span>Si accende &lt;da sola&gt;</span>", source)
        # Il nome nella variabile e nel suo elemento; l'etichetta che copy.json non scrive resta
        # quella d'esempio del blocco.
        self.assertIn('data-var-text="name">Lumen &amp; co</h2>', source)
        self.assertIn("In breve", source)
        self.assertIn('data-var-text="tag_who">Chi è<', source)
        for absent in ('data-block="numero"', 'data-block="foto"', 'data-block="dove"'):
            self.assertNotIn(absent, source)


if __name__ == "__main__":
    unittest.main()
