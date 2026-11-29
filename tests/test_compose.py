"""A post in its formats, written by HyperFrames from its Scene Plans: the carousel slides and the
reel scenes from the blocks."""

import os
import re
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from reelforge import compose, content, hyperframes, models
from reelforge.blocks import CATALOG, Sound
from reelforge.hyperframes import HyperFrames

from .examples import FIGURE, audio_brand

# The composed post of an explainer, with only the fields the blocks read. The posts of the brand
# pack models are tested by the projects that have them (here, the reference of the card model).
EXPLAINER_POST = {"format": models.EXPLAINER, "hook_text": "Equity? Zero panico.", "emoji": "📚"}


def carousel(post: dict) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "assets").mkdir()
        plan = compose.carousel_plan(models.model_of(post).carousel(post))
        hyperframes.write_carousel(project, post, plan)
        return (project / "index.html").read_text()


def reel(post: dict) -> tuple[float, str]:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        model = models.model_of(post)
        plan = compose.reel_plan(post, model.reel(post), music="assets/my-music.mp3")
        hyperframes.write_reel(project, post, plan)
        return plan.seconds, (project / "index.html").read_text()


def explainer(*slides: dict) -> dict:
    return EXPLAINER_POST | {"slides": list(slides)}


class ExplainTest(unittest.TestCase):
    def test_the_carousel_can_load_gsap_from_its_own_assets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "gsap.min.js"
            script.write_bytes(b"/* locally provisioned animation library */")
            project = root / "carousel"
            project.mkdir()
            post = explainer({"tag": "Uno", "title": "Due", "text": "Tre.", "pose": "spiega"})
            plan = compose.carousel_plan(models.model_of(post).carousel(post))
            with patch.dict(os.environ, {"REELFORGE_GSAP_PATH": str(script)}):
                HyperFrames().carousel(project, post, plan)
            source = (project / "index.html").read_text()
            self.assertIn('<script src="assets/gsap.min.js"></script>', source)
            self.assertNotIn("cdn.jsdelivr.net/npm/gsap", source)
            self.assertEqual((project / "assets/gsap.min.js").read_bytes(), script.read_bytes())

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
        # Cover, the two slides and the closing: four seconds, numbered from 1/4 to 4/4.
        self.assertEqual(hyperframes.ROOT_DURATION.search(source)[2], "4")
        for n in range(1, 5):
            self.assertIn(f'class="count">{n}/4<', source)
        self.assertEqual(
            [m[0].split('data-start="')[1] for m in hyperframes.SECTION_START.finditer(source)],
            ['0"', '1"', '2"', '3"'],
        )
        self.assertIn('<p class="card">Una legge &amp; un registro.</p>', source)
        self.assertIn('<span class="bullet">✅</span><span>Nata da &lt;5 anni</span>', source)
        self.assertIn("slide--ink", source)
        # The second slide on the left, with its pose.
        self.assertIn('class="stage stage--left"', source)
        self.assertIn('src="assets/presenter/indica.png"', source)
        self.assertNotIn("Un pezzo dell'azienda", source)
        # The hook of the cover, from the variables.
        self.assertIn('data-var-text="hook_text">Equity? Zero panico.</h1>', source)

    def test_a_slide_with_a_value_shows_the_figure_and_its_source(self) -> None:
        source = carousel(explainer(dict(FIGURE)))
        self.assertIn('<p class="figure display">1.200</p>', source)
        self.assertIn('<p class="figure-label">aziende con un piano</p>', source)
        self.assertIn('<p class="source">Fonte: dati.example</p>', source)

    def test_each_block_brings_its_css_once_inside_its_scope(self) -> None:
        text = {"tag": "Cos'è", "title": "Uno", "text": "Una legge.", "pose": "spiega"}
        source = carousel(explainer(text, dict(text, pose="pensa")))
        self.assertEqual(source.count(':where([data-block="punto"]) {'), 1)
        self.assertEqual(source.count('<section data-block="punto"'), 2)
        self.assertNotIn(':where([data-block="numero"])', source)


class IllustrationTest(unittest.TestCase):
    """An illustration instead of the text: in the card, with its caption if any, in the carousel
    and in the reel."""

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
    """A full-width image: as the first slide it is the cover, with the post's tag and the swipe
    hint in the carousel; inside the post, only its title and its tag."""

    MEME = {"kind": "immagine", "image": "meme.png", "title": "EU Inc, il piano"}
    POST = explainer(
        dict(MEME, image_has_presenter=True),
        {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"},
        {"kind": "immagine", "image": "carta.webp", "title": "Poi"},
    ) | {"tag_hook": "Da sapere & basta"}

    def test_the_cover_is_the_image_instead_of_the_model_one(self) -> None:
        source = carousel(self.POST)
        self.assertNotIn('data-block="copertina"', source)
        self.assertEqual(source.count('<section data-block="immagine"'), 2)
        self.assertIn('src="assets/illustrations/meme.png"', source)
        self.assertIn('src="assets/illustrations/carta.webp"', source)
        self.assertIn('class="title display">EU Inc, il piano</h2>', source)
        # The post's tag on the cover; the swipe hint only there; the later slide without a tag.
        self.assertIn('class="tag">Da sapere &amp; basta</span>', source)
        self.assertIn('class="tag"></span>', source)
        self.assertEqual(source.count("Scorri →"), 1)
        self.assertNotIn("<!-- cover -->", source)
        self.assertIn('class="slide slide--lime clip"', source)
        for n in range(1, 5):
            self.assertIn(f'class="count">{n}/4<', source)

    def test_the_reel_opens_on_the_image_for_four_seconds(self) -> None:
        total, source = reel(self.POST)
        # The image 4 s, the point 4, the later image 4, the closing 3.
        self.assertEqual(total, 15)
        self.assertRegex(source, r'data-block="immagine"[^>]*data-start="0" data-duration="4"')
        self.assertRegex(source, r'data-block="immagine"[^>]*data-start="8" data-duration="4"')
        self.assertNotIn('data-block="copertina"', source)
        self.assertNotIn("Scorri", source)
        self.assertEqual(source.count("blocks.immagine = "), 1)
        self.assertEqual(content.first_scene(self.POST), 4)


class NoPresenterTest(unittest.TestCase):
    """A slide without the presenter (`"presenter": false`): the card takes all the room."""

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
    """A half-bust expression: under the card in the carousel, resting on the bottom in the reel."""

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
    def setUp(self) -> None:
        audio_brand(self)

    def test_each_slide_becomes_a_scene_as_long_as_it_takes_to_read(self) -> None:
        short = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        long = {
            "tag": "Regole",
            "title": "Tutte queste",
            "items": [["✅", "Società di capitali piccola o media"]] * 8,
            "pose": "indica",
        }
        total, source = reel(explainer(short, long))
        # Cover 3 s, the short slide 4 (the minimum), the long one 9 (the maximum), closing 3.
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
        # A cut at the start of each scene and of the closing, each with its whoosh.
        for n, change in enumerate((3, 7, 16), start=1):
            self.assertIn(f'id="whoosh-{n}" class="clip" data-start="{change - 0.25:g}"', source)
        self.assertIn('class="presenter presenter--left"', source)
        self.assertIn('src="assets/presenter/indica.png"', source)
        self.assertNotIn("Un pezzo dell'azienda", source)
        # The script of each block, only once.
        self.assertEqual(source.count("blocks.punto = "), 1)


class ReelSoundsTest(unittest.TestCase):
    def setUp(self) -> None:
        audio_brand(self)

    """The sounds are data of the Scene Plan: the writer makes their clips."""

    def test_the_templates_of_the_reel_declare_no_sound(self) -> None:
        # The engine blocks, those of the test brand pack and the page and the cut of the reel.
        folders = [
            hyperframes.pages("reel"),
            *(block.templates(HyperFrames.name) for block in CATALOG.values()),
        ]
        found = sorted(path for folder in folders for path in folder.glob("*.html"))
        self.assertIn(hyperframes.pages("reel") / "cut.html", found)
        for path in found:
            self.assertNotIn("<audio", path.read_text(), path)

    def test_the_writer_puts_each_sound_of_the_plan_at_its_time_and_volume(self) -> None:
        post = explainer()
        model = models.model_of(post)
        plan = compose.reel_plan(post, model.reel(post), music="assets/my-music.mp3")
        cover = plan.scenes[0]
        sticker = replace(cover.sounds[0], at=1.5, volume=0.5)
        plan = replace(plan, scenes=(replace(cover, sounds=(sticker,)), *plan.scenes[1:]))
        with tempfile.TemporaryDirectory() as tmp:
            hyperframes.write_reel(Path(tmp), post, plan)
            source = (Path(tmp) / "index.html").read_text()
        self.assertRegex(
            source, r'<audio [^>]*id="sfx-sticker"[^>]*data-start="1.5"[^>]*data-volume="0.5"'
        )
        self.assertRegex(source, r'<audio [^>]*id="sfx-end"[^>]*data-start="3.4"')
        self.assertRegex(source, r'<audio [^>]*id="whoosh-1"[^>]*data-start="2.75"')

    def test_the_writer_mixes_on_the_hyperframes_tracks_in_their_order(self) -> None:
        # The explainer: the whoosh of the cut, then its music, then the sticker of the cover
        # and the «pop» of the closing of the test brand pack, each with its element id.
        _, source = reel(explainer())
        clips = re.findall(
            r'<audio (?:data-hf-id="([^"]+)" )?id="([^"]+)"[^>]*index="(\d+)"', source
        )
        self.assertEqual(
            clips,
            [
                ("hf-9x5y", "whoosh-1", "3"),
                ("hf-o2hm", "bgm", "4"),
                ("hf-1tf1", "sfx-sticker", "5"),
                ("hf-lrfg", "sfx-end", "6"),
            ],
        )

    def test_the_writer_takes_the_place_of_the_music_from_the_plan_not_the_model(self) -> None:
        # The same explainer with a plan that mixes the music before the whooshes: the music
        # shares their track and comes first, as in a model that says nothing.
        post = explainer()
        plan = compose.reel_plan(
            post, models.model_of(post).reel(post), music="assets/my-music.mp3"
        )
        with tempfile.TemporaryDirectory() as tmp:
            hyperframes.write_reel(Path(tmp), post, replace(plan, music_after_cuts=False))
            source = (Path(tmp) / "index.html").read_text()
        clips = re.findall(r'<audio [^>]*id="([^"]+)"[^>]*index="(\d+)"', source)
        self.assertEqual(clips[:2], [("bgm", "3"), ("whoosh-1", "3")])

    def test_a_block_sound_without_its_hyperframes_track_stops_naming_the_file(self) -> None:
        post = explainer()
        plan = compose.reel_plan(
            post, models.model_of(post).reel(post), music="assets/my-music.mp3"
        )
        cover = plan.scenes[0]
        new = Sound("sfx-new", "assets/sfx/pop.mp3", 0.72, 0.7)
        plan = replace(plan, scenes=(replace(cover, sounds=(new,)), *plan.scenes[1:]))
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit) as stop:
            hyperframes.write_reel(Path(tmp), post, plan)
        self.assertIn(
            str(CATALOG["copertina"].folder / "hyperframes/reel.json"), str(stop.exception)
        )
        self.assertIn("«sfx-new»", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
