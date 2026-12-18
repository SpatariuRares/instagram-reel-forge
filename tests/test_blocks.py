"""The block catalog and the models, with the test brand pack: every block has its render, its
rules and its measures, and the models pick only blocks of the catalog."""

import re
import unittest

from reelforge import brand, content, models, presenter, render
from reelforge.blocks import CATALOG, FOLDER, FORMATS, Check
from reelforge.hyperframes import HyperFrames
from reelforge.language import localized
from reelforge.rules import stale

from .examples import FACTS, FIGURE

ROOT = re.compile(r"<(section|div) data-block=\"([^\"]+)\"")
# The templates the tests read: those of the HyperFrames Renderer.
RENDERER = HyperFrames.name


class CatalogTest(unittest.TestCase):
    def test_an_old_italian_block_name_stops_with_its_new_name(self) -> None:
        for old, new in (("punto", "point"), ("copertina", "cover"), ("chiusura", "closing")):
            with self.subTest(old), self.assertRaises(SystemExit) as stop:
                CATALOG[old]
            self.assertIn(f"«{old}» is now «{new}»", str(stop.exception.code))
        # A name that was never a block stays an ordinary missing key.
        with self.assertRaises(KeyError):
            CATALOG["nessuno"]

    def test_every_folder_is_a_block_with_its_own_name(self) -> None:
        # The engine ones and the brand pack ones, each with its own folder.
        pack = brand.current().blocks
        folders = sorted(
            p.parent for p in [*FOLDER.glob("*/__init__.py"), *pack.glob("*/__init__.py")]
        )
        self.assertEqual(sorted(block.folder for block in CATALOG.values()), folders)
        for name, block in CATALOG.items():
            self.assertEqual(block.name, name)
            self.assertEqual(block.folder.name, name)
        self.assertEqual(
            sorted(name for name, block in CATALOG.items() if block.folder.parent == pack),
            ["closing"],
        )

    def test_every_block_renders_in_a_format_with_its_root_tagged(self) -> None:
        for name, block in CATALOG.items():
            with self.subTest(name):
                self.assertTrue(block.formats(RENDERER), "no render")
                for format in block.formats(RENDERER):
                    roots = ROOT.findall(block.part(RENDERER, format, "html"))
                    self.assertEqual([root[1] for root in roots], [name])
                # CSS and JS only next to its render, and the reel script with the block name.
                for format in FORMATS:
                    if format not in block.formats(RENDERER):
                        self.assertEqual(block.part(RENDERER, format, "css"), "")
                        self.assertEqual(block.part(RENDERER, format, "js"), "")
                if "reel" in block.formats(RENDERER):
                    self.assertIn(f"blocks.{name} = (scene) =>", block.part(RENDERER, "reel", "js"))

    def test_no_block_shows_a_phrase_that_is_no_longer_true(self) -> None:
        for name, block in CATALOG.items():
            for format in block.formats(RENDERER):
                with self.subTest(f"{name} ({format})"):
                    self.assertEqual(stale(block.part(RENDERER, format, "html")), [])

    def test_a_block_in_the_reel_knows_how_long_it_lasts(self) -> None:
        for name, block in CATALOG.items():
            with self.subTest(name):
                self.assertEqual(block.seconds is not None, "reel" in block.formats(RENDERER))

    def test_the_variables_of_a_block_are_the_texts_of_its_parts(self) -> None:
        for name, block in CATALOG.items():
            for variable in block.variables:
                shown = re.compile(rf'data-var-text="{variable["id"]}"[^>]*>([^<]*)<')
                for format in block.formats(RENDERER):
                    for text in shown.findall(block.part(RENDERER, format, "html")):
                        with self.subTest(name, variable=variable["id"], format=format):
                            self.assertEqual(text, localized(variable["default"]))

    def test_the_poses_of_a_block_are_in_every_outfit(self) -> None:
        cast = brand.current().presenter
        outfits = [p for p in cast.folder.iterdir() if (p / f"{cast.poses[0]}.png").exists()]
        for name, block in CATALOG.items():
            for role in block.poses:
                pose = presenter.pose(cast, role)
                for outfit in outfits:
                    with self.subTest(name, pose=pose, outfit=outfit.name):
                        self.assertTrue((outfit / f"{pose}.png").exists())

    def test_the_themes_of_a_block_are_known(self) -> None:
        for name, block in CATALOG.items():
            with self.subTest(name):
                self.assertFalse(block.theme and block.themes, "fixed or a choice, not both")
                for theme in (block.theme, *block.themes):
                    self.assertIn(theme, (None, "lime", "chiaro", "nero", "tenue"))

    def test_each_block_checks_its_own_rules(self) -> None:
        research = {FACTS[0]["url"]: FACTS[0]["fact"]}
        cases = [
            ("number", {"value": "1.200.000", "label": "x", "source": FIGURE["source"]}, "value"),
            ("list", {"title": "Tre", "items": [["💡", "Luce"]]}, "1 rows"),
            ("photo", {"photo": 2}, "«photo»"),
            ("point", dict(FIGURE, pose="ciao"), "the cover and the closing"),
            ("who", {"theme": "nero"}, "always «chiaro»"),
            ("image", {"image": "meme.png", "title": "Il piano", "pose": "pensa"}, "pose"),
        ]
        for name, slide, problem in cases:
            with self.subTest(name):
                found = CATALOG[name].problems_of(slide, Check("slide 1", research, ["a.jpg"]))
                self.assertTrue(any(problem in p for p in found), found)


class ModelsTest(unittest.TestCase):
    def test_both_models_use_only_blocks_of_the_catalog_in_their_formats(self) -> None:
        card = {"slides": [{"kind": kind} for kind in models.model_of({}).kinds]}
        explainer = {"format": models.EXPLAINER, "slides": [dict(FIGURE), dict(FIGURE)]}
        for model, post in ((models.model_of({}), card), (models.EXPLAINER_MODEL, explainer)):
            for format in FORMATS:
                for slide in getattr(model, format)(post):
                    with self.subTest(model.name, format=format, kind=slide["kind"]):
                        self.assertIn(format, CATALOG[slide["kind"]].formats(RENDERER))

    def test_a_post_without_format_has_the_default_model_of_the_brand_pack(self) -> None:
        self.assertEqual(models.model_of({}).name, "scheda")
        self.assertEqual([model.name for model in models.all_models()], ["scheda", "explainer"])

    def test_an_explainer_wraps_its_points_and_alternates_them(self) -> None:
        post = {"format": models.EXPLAINER, "slides": [{"pose": "spiega"}] * 4}
        self.assertIs(models.model_of(post), models.EXPLAINER_MODEL)
        slides = models.EXPLAINER_MODEL.carousel(post)
        self.assertEqual([slide["kind"] for slide in slides], ["cover", *["point"] * 4, "closing"])
        self.assertEqual(
            [(s["theme"], s["side"]) for s in slides[1:-1]],
            [
                ("chiaro", "destra"),
                ("nero", "sinistra"),
                ("tenue", "destra"),
                ("chiaro", "sinistra"),
            ],
        )

    def test_a_first_image_is_the_cover_of_an_explainer(self) -> None:
        meme = {"kind": "image", "image": "meme.png", "title": "EU Inc, il piano"}
        post = {"format": models.EXPLAINER, "slides": [meme, {"pose": "spiega"}, dict(meme)]}
        for format in FORMATS:
            slides = getattr(models.EXPLAINER_MODEL, format)(post)
            with self.subTest(format):
                self.assertEqual(
                    [slide["kind"] for slide in slides],
                    ["image", "point", "image", "closing"],
                )
                # The cover on lime; the following slides take turns with the backgrounds,
                # starting from the first, as before.
                self.assertEqual(slides[0], dict(meme, cover=True, theme="lime"))
                self.assertEqual([s["theme"] for s in slides[1:3]], ["chiaro", "nero"])
                self.assertNotIn("cover", slides[2])
        # A first slide that cannot open the post leaves the model's own cover.
        later = dict(post, slides=[{"pose": "spiega"}, meme])
        self.assertEqual(models.EXPLAINER_MODEL.carousel(later)[0], {"kind": "cover"})

    def test_a_slide_can_choose_the_side_of_the_presenter(self) -> None:
        post = {"format": models.EXPLAINER, "slides": [{"side": "sinistra"}, {}, {}]}
        sides = [slide["side"] for slide in models.EXPLAINER_MODEL.carousel(post)[1:-1]]
        self.assertEqual(sides, ["sinistra", "sinistra", "destra"])

    def test_the_previews_pass_the_rules_and_show_every_block(self) -> None:
        shown = set()
        for model in models.all_models():
            post = content.composed(model.name, render.examples_of(model))
            self.assertIs(models.model_of(post), model)
            shown |= {s["kind"] for f in FORMATS for s in getattr(model, f)(post)}
        # scene3d draws the brand pack's own Three.js models, which the bundled examples do not
        # have: its preview is `reelforge three preview` (tests/test_three.py).
        self.assertEqual(shown, set(CATALOG) - {"scene3d"})

    def test_the_reel_of_an_explainer_lasts_its_scenes(self) -> None:
        post = {"format": models.EXPLAINER, "slides": [dict(FIGURE)]}
        # Cover 3, the figure 4 (the minimum), closing 3.
        self.assertEqual(models.EXPLAINER_MODEL.reel_seconds(post), 10)
        # An image as the cover lasts 4 seconds.
        meme = {"kind": "image", "image": "meme.png", "title": "Il piano"}
        self.assertEqual(models.EXPLAINER_MODEL.reel_seconds(dict(post, slides=[meme, FIGURE])), 11)


if __name__ == "__main__":
    unittest.main()
