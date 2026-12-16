"""The assets a brand pack requires of its template (`[[assets.required]]` of brand.toml), the
assets a post declares slide by slide (`assets.json`), and the inspiration references of
facts.json, which are never cited: only `research` is."""

import json
from unittest import mock

from reelforge import brand, config, hyperframes, renderer

from .examples import run_cli
from .test_handoff import HandoffProjectTest

VIDEO = "https://www.youtube.com/watch?v=insp1r4t10n"
AUTHOR = "Giulia Ispira"
SOURCE = "https://openai.com/index/skydive/"


class RequiredAssetsTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        self.write_config(formats=("reel", "carousel"))
        self.logo = self.brand_dir / "logo.png"
        self.logo.write_bytes(b"logo")

    def require(self, table: str) -> None:
        file = self.brand_dir / "brand.toml"
        file.write_text(file.read_text() + "\n" + table)
        brand.current.cache_clear()
        config.project.cache_clear()

    def test_a_missing_required_logo_names_the_slides_and_the_file_before_the_render(self):
        self.require('[[assets.required]]\nfile = "brand/logo.png"\nblocks = ["cover"]\n')
        self.write_explainer("skydive", slide_count=2, formats=["carousel"])
        self.assertEqual(run_cli("check", "skydive")[1], 0)
        self.logo.unlink()
        expected = (
            f"skydive: slide 1 (cover) needs {self.root / 'brand/logo.png'}, which is missing "
            "(required by the brand pack)"
        )
        for command in ("check", "fill", "render"):
            with self.subTest(command=command):
                printed, code = run_cli(command, "skydive")
                self.assertEqual(printed, "")
                self.assertEqual(code, expected)
                self.assertFalse((self.root / "out/skydive").exists())

    def test_without_blocks_every_slide_needs_the_asset(self):
        self.require('[[assets.required]]\nfile = "brand/missing.png"\n')
        self.write_explainer("skydive", slide_count=2, formats=["carousel"])
        _, code = run_cli("check", "skydive")
        self.assertEqual(
            code,
            f"skydive: slides 1, 2, 3, 4 (cover, point, point, closing) need "
            f"{self.root / 'brand/missing.png'}, which is missing (required by the brand pack)",
        )

    def test_a_reel_only_post_does_not_need_the_carousel_assets(self):
        self.require('[[assets.required]]\nfile = "brand/missing.png"\n')
        self.write_explainer("skydive", slide_count=2, formats=["reel"])
        self.assertEqual(run_cli("check", "skydive")[1], 0)

    def test_a_wrong_assets_table_stops_every_command(self):
        for table, reason in (
            ('[assets]\nrequired = "x"\n', "assets.required is a list of tables"),
            ("[[assets.required]]\nblocks = []\n", "assets.required[0].file is missing"),
            (
                '[[assets.required]]\nfile = "x"\nblocks = "cover"\n',
                "assets.required[0].blocks is a list of block names",
            ),
            ('[[assets.required]]\nfile = "x"\nslides = 1\n', "assets.required[0].slides"),
        ):
            with self.subTest(table=table):
                (self.brand_dir / "brand.toml").write_text(
                    (self.brand_dir / "brand.toml")
                    .read_text()
                    .split("\n[assets]")[0]
                    .split("\n[[assets.required]]")[0]
                )
                self.require(table)
                _, code = run_cli("info")
                self.assertIsInstance(code, str)
                self.assertIn(reason, code)

    def test_post_assets_are_checked_slide_by_slide(self):
        folder = self.write_explainer("skydive", slide_count=2, formats=["carousel"])
        (folder / "logos").mkdir()
        (folder / "logos/openai.com.png").write_bytes(b"png")
        (folder / "assets.json").write_text(
            json.dumps({"slides": {"2": ["logos/openai.com.png"], "3": ["logos/alter.png"]}})
        )
        _, code = run_cli("check", "skydive")
        self.assertEqual(
            code, f"skydive: slide 3 needs logos/alter.png, which is missing in {folder}"
        )
        (folder / "logos/alter.png").write_bytes(b"")
        _, code = run_cli("check", "skydive")
        self.assertEqual(
            code, f"skydive: slide 3 needs logos/alter.png, which is empty in {folder}"
        )
        for slides, reason in (
            ({"9": ["logos/openai.com.png"]}, "assets.json: slide 9 is not a slide of the post"),
            ({"2": ["../facts.json"]}, "slide 2: ../facts.json is outside the post folder"),
            ({"2": "logos/openai.com.png"}, "assets.json: slides.2 is a list of files"),
        ):
            with self.subTest(slides=slides):
                (folder / "assets.json").write_text(json.dumps({"slides": slides}))
                _, code = run_cli("check", "skydive")
                self.assertIsInstance(code, str)
                self.assertIn(reason, code)
        (folder / "logos/alter.png").write_bytes(b"png")
        (folder / "assets.json").write_text(
            json.dumps({"slides": {"2": ["logos/openai.com.png"], "3": ["logos/alter.png"]}})
        )
        self.assertEqual(run_cli("check", "skydive")[1], 0)


class InspirationTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        self.write_config(formats=("reel", "carousel"))
        self.folder = self.write_explainer(
            "skydive",
            slide_count=2,
            formats=["carousel"],
            caption="Saving every month? Here is what happens. 📈\n\nDetails inside.",
        )
        copy = json.loads((self.folder / "copy.json").read_text())
        # A figure from the public source: the slide credits it.
        copy["slides"][0].pop("text")
        copy["slides"][0] |= {"value": "15", "label": "apps it replaces", "source": SOURCE}
        (self.folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        self.write_facts()

    def write_facts(self, **changes: object) -> None:
        facts = {
            "name": "Skydive",
            "research": [{"url": SOURCE, "fact": "Skydive replaces 15 apps."}],
            "inspiration": [{"url": VIDEO, "author": AUTHOR, "title": "Ten AI apps"}],
            **changes,
        }
        (self.folder / "facts.json").write_text(json.dumps(facts, ensure_ascii=False))

    def test_the_inspiration_video_never_reaches_caption_or_credits(self):
        printed, code = run_cli("render", "skydive")
        self.assertEqual(code, 0, code)
        out = self.root / "out/skydive"
        caption = (out / "caption.txt").read_text()
        handoff_json = run_cli("handoff", "skydive", "--json")[0]
        # The page of the carousel, written by the real Renderer (no binaries for fill).
        with mock.patch.dict(renderer.ADAPTERS, {"hyperframes": hyperframes.HyperFrames}):
            self.assertEqual(run_cli("fill", "skydive")[1], 0)
        carousel = (out / "carousel/index.html").read_text()
        self.assertIn("openai.com", carousel)
        for text in (caption, handoff_json, (out / "handoff.json").read_text(), carousel):
            for secret in (VIDEO, AUTHOR, "insp1r4t10n", "youtube"):
                self.assertNotIn(secret, text)

    def test_the_caption_cannot_cite_the_inspiration(self):
        for mention in (VIDEO, AUTHOR.upper()):
            with self.subTest(mention=mention):
                copy = json.loads((self.folder / "copy.json").read_text())
                copy["caption"] = f"Ispirato da {mention}"
                (self.folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
                _, code = run_cli("check", "skydive")
                self.assertIsInstance(code, str)
                self.assertIn(
                    "the caption names the inspiration of facts.json "
                    f"({VIDEO}): only research is cited",
                    code,
                )

    def test_a_slide_cannot_take_the_inspiration_as_its_source(self):
        copy = json.loads((self.folder / "copy.json").read_text())
        copy["slides"][0]["source"] = VIDEO
        (self.folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        _, code = run_cli("check", "skydive")
        self.assertIsInstance(code, str)
        self.assertIn(VIDEO, code)

    def test_a_reference_cannot_be_both_inspiration_and_research(self):
        self.write_facts(inspiration=[{"url": SOURCE}])
        _, code = run_cli("check", "skydive")
        self.assertIsInstance(code, str)
        self.assertIn(f"{SOURCE} is both research and inspiration in facts.json", code)

    def test_a_wrong_inspiration_list_stops(self):
        self.write_facts(inspiration=[{"author": AUTHOR}])
        _, code = run_cli("check", "skydive")
        self.assertIsInstance(code, str)
        self.assertIn("inspiration[0].url is missing or not a string", code)


class FactsCoreTest(HandoffProjectTest):
    def test_the_facts_core_checks_inspiration_and_keeps_it_on_rewrite(self):
        from reelforge import facts

        good = {"name": "x", "research": [], "inspiration": [{"url": VIDEO, "author": AUTHOR}]}
        self.assertIsNone(facts.core_problem(good))
        self.assertEqual(
            facts.core_problem(good | {"inspiration": [{"author": AUTHOR}]}),
            "inspiration[0].url is missing or not a string",
        )
        self.assertIn("inspiration", facts.KEPT)
