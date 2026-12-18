"""Layout variants of a block: the brand pack declares them in `[layouts.<block>]` of brand.toml,
each with the contents it needs; a slide picks one with `layout` in copy.json, `reelforge check`
holds it to the declared ones, and the fill writes it as `data-layout` on the root element of the
block, where the brand pack's CSS draws it."""

import json
import re
from unittest import mock

from reelforge import brand, info, renderer
from reelforge.blocks import CATALOG, Check
from reelforge.brand import BrandError
from reelforge.hyperframes import HyperFrames

from .examples import run_cli
from .test_handoff import HandoffProjectTest

LAYOUTS = """
[layouts.point]
number = { needs = ["value"] }
hero = { needs = ["image"] }
split = {}
quote = {}
"""


class LayoutsTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        self.write_config(formats=("carousel", "reel"))
        self.declare(LAYOUTS)

    def declare(self, toml: str) -> None:
        file = self.brand_dir / "brand.toml"
        file.write_text(file.read_text() + toml)
        brand.current.cache_clear()

    def post(self, **slides: dict) -> None:
        """The explainer `skydive`, its point slides (1-based) changed as `slides` says."""
        folder = self.write_explainer("skydive", slide_count=7, formats=["carousel", "reel"])
        copy = json.loads((folder / "copy.json").read_text())
        for number, change in slides.items():
            copy["slides"][int(number.removeprefix("s")) - 1].update(change)
        (folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))

    def check(self) -> tuple[str, object]:
        return run_cli("check", "skydive")

    def test_the_brand_pack_layouts_are_read_with_the_contents_they_need(self) -> None:
        self.assertEqual(
            brand.current().layouts,
            {"point": {"number": ("value",), "hero": ("image",), "split": (), "quote": ()}},
        )

    def test_a_declared_layout_passes_the_check(self) -> None:
        self.post(s1={"layout": "split"}, s2={"layout": "quote"})
        self.assertEqual(self.check(), ("skydive: the rules hold\n", 0))

    def test_an_unknown_layout_fails_with_the_slide_and_the_declared_ones(self) -> None:
        self.post(s2={"layout": "mosaic"})
        _, code = self.check()
        self.assertIn(
            "slide 2 (Point two): unknown layout «mosaic», they are number, hero, split, quote",
            str(code),
        )

    def test_a_layout_missing_the_contents_it_needs_fails(self) -> None:
        self.post(s3={"layout": "number"})
        _, code = self.check()
        self.assertIn("slide 3 (Point three): the layout «number» needs value", str(code))

    def test_a_layout_on_a_block_without_layouts_fails(self) -> None:
        slide = {"question": "Why save every month?", "layout": "split"}
        found = CATALOG["question"].problems_of(slide, Check("slide 1 (cover)", {}))
        self.assertIn(
            "slide 1 (cover): the block «question» has no layouts in brand.toml "
            "([layouts.question])",
            found,
        )

    def test_the_fill_writes_the_layout_on_the_root_of_the_slide_and_the_scene(self) -> None:
        self.post(s1={"layout": "split"}, s4={"layout": "quote"})
        with mock.patch.dict(renderer.ADAPTERS, {"hyperframes": HyperFrames}):
            run_cli("fill", "skydive")
        for format in ("carousel", "reel"):
            with self.subTest(format=format):
                page = (self.root / "out/skydive" / format / "index.html").read_text()
                roots = re.findall(r'<section data-block="point"[^>]*>', page)
                layouts = [re.search(r'data-layout="(\w+)"', root) for root in roots]
                self.assertEqual(
                    [found[1] if found else None for found in layouts],
                    ["split", None, None, "quote", None, None, None],
                )

    def test_info_lists_the_layouts_for_the_writer(self) -> None:
        found = info.describe()
        self.assertEqual(
            found["brand"]["layouts"],
            {"point": {"number": ["value"], "hero": ["image"], "split": [], "quote": []}},
        )


class LayoutsDeclarationTest(HandoffProjectTest):
    def load(self, toml: str) -> None:
        file = self.brand_dir / "brand.toml"
        # A key outside any table goes before the first one.
        saved = file.read_text()
        file.write_text(saved + toml if toml.startswith("[") else toml + saved)
        brand.load(self.brand_dir, self.root)

    def test_without_layouts_no_block_has_any(self) -> None:
        self.assertEqual(brand.load(self.brand_dir, self.root).layouts, {})

    def test_a_malformed_declaration_is_refused_with_its_key(self) -> None:
        for toml, key in (
            ('layouts = "split"\n', "layouts"),
            ('[layouts]\npoint = ["split"]\n', "layouts.point"),
            ("[layouts.point]\nsplit = 3\n", "layouts.point.split"),
            ('[layouts.point]\nsplit = { width = "half" }\n', "layouts.point.split.width"),
            ('[layouts.point]\nsplit = { needs = "value" }\n', "layouts.point.split.needs"),
            ('[layouts.point]\n"Big Number" = {}\n', "layouts.point.Big Number"),
        ):
            with self.subTest(toml=toml):
                file = self.brand_dir / "brand.toml"
                saved = file.read_text()
                with self.assertRaises(BrandError) as error:
                    self.load(toml)
                file.write_text(saved)
                self.assertIn(key, str(error.exception))
