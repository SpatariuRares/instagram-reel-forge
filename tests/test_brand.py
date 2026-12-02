"""The brand pack: brand.toml in the brand folder gives the name and the mark, the tokens file, the
fonts and the sounds, and the presenter, which is optional. The generated projects take from there
everything that belongs to the brand: with a fake brand pack (other tokens, another name, no
presenter) nothing is left of the project's brand pack (the test one, tests/fixture/brand/).

The brand pack paths are relative to the project root; here a temporary project, with the fake
files written by the test. No network, no HyperFrames, no music."""

import io
import json
import shutil
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from reelforge import blocks, brand, cli, hyperframes, models, render
from reelforge.blocks import CATALOG, Check
from reelforge.brand import BrandError

from .examples import FAKE_TOML, importable, write_fake_brand

# The brand pack of the test project, which the projects of the fake one must not show.
PROJECT_TOKENS = Path(__file__).resolve().parent / "fixture/brand/tokens.css"

# An explainer without poses: the fake brand pack has no presenter.
EXPLAINER = {
    "format": "explainer",
    "name": "Il faro",
    "hook": "Perché il faro gira? Tre risposte brevi. 💡",
    "emoji": "💡",
    "tag_hook": "Da sapere",
    "reel_seconds": 40,
    "caption": "Perché il faro gira? Tre risposte brevi. 💡\n\nUna prova del brand pack finto.",
    "slides": [
        {
            "tag": "Luce",
            "title": "Si vede da lontano",
            "text": "Un fascio stretto arriva più in là.",
        },
        {"tag": "Ritmo", "title": "Ogni faro ha il suo", "text": "Le pause dicono quale faro è."},
    ],
}


# A block and a model of the fake brand pack, with the same contract as the engine ones: the
# showcase of a lighthouse, the engine cover and then the lighthouse, on black.
FAKE_BLOCKS = """
[blocks]
folder = "marca/blocchi"

[models]
folder = "marca/modelli"
default = "vetrina"
"""
LIGHTHOUSE = {
    "__init__.py": """\
        from reelforge.blocks import Block, variable

        BLOCK = Block(
            name="faro",
            theme="nero",
            once=True,
            variables=(variable("keeper", "Chi tiene il faro", "Il guardiano"),),
            seconds=lambda slide, post: 2,
        )
        """,
    "carousel.html": """\
        <section data-block="faro" id="faro" class="slide slide--ink clip"
          data-start="0" data-duration="1" data-track-index="0">
          <div class="top">
            <!-- brand -->
            <span class="count">2/2</span>
          </div>
          <h2 class="display" data-var-text="keeper">Il guardiano</h2>
        </section>
        """,
    "carousel.css": ".display {\n  letter-spacing: 0.02em;\n}\n",
    "reel.html": """\
        <section data-block="faro" id="faro-scene" class="scene slide--ink clip"
          data-start="0" data-duration="2" data-track-index="1">
          <!-- brand -->
          <h2 class="display" data-var-text="keeper">Il guardiano</h2>
        </section>
        """,
    "reel.js": "blocks.faro = (scene) => {\n  slam('#faro-scene h2', start(scene));\n};\n",
}
SHOWCASE = """\
from reelforge.models import Model
from reelforge.texts import hook_text

SLIDES = ({"kind": "cover"}, {"kind": "faro"})


def compose(cf, folder, copy):
    return copy | {"hook_text": hook_text(copy["hook"]), "caption": copy["hook"]}


MODEL = Model(
    name="vetrina",
    carousel=lambda post: [dict(slide) for slide in SLIDES],
    reel=lambda post: [dict(slide) for slide in SLIDES],
    kinds=("faro",),
    compose=compose,
)
"""


def write_fake_blocks(folder: Path) -> None:
    """The «faro» block and the «vetrina» model in the fake brand pack in `folder`, declared in
    brand.toml: its BLOCK in the block folder, its templates in the folder of the Renderer."""
    block = folder / "blocchi/faro"
    (block / "hyperframes").mkdir(parents=True)
    for name, text in LIGHTHOUSE.items():
        target = block if name == "__init__.py" else block / "hyperframes"
        (target / name).write_text(textwrap.dedent(text))
    (folder / "modelli").mkdir()
    (folder / "modelli/vetrina.py").write_text(SHOWCASE)
    (folder / "brand.toml").write_text(FAKE_TOML + FAKE_BLOCKS)


def texts(folder: Path) -> dict[str, str]:
    """The text files of the projects, by relative name."""
    return {
        path.relative_to(folder).as_posix(): path.read_text()
        for path in sorted(folder.rglob("*"))
        if path.is_file() and path.suffix in (".html", ".css", ".js", ".json", ".svg")
    }


class FakeBrandTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.fake = brand.load(write_fake_brand(self.root), self.root)
        patcher = mock.patch.object(brand, "current", lambda: self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def generate(self) -> Path:
        content, out = self.root / "contenuti", self.root / "rese"
        (content / "faro").mkdir(parents=True)
        (content / "faro/copy.json").write_text(json.dumps(EXPLAINER, ensure_ascii=False))
        with (
            mock.patch.object(render, "music", lambda *_: None),
            redirect_stdout(io.StringIO()),
        ):
            render.prepare("faro", content, out)
        return out / "faro"

    def test_the_projects_of_a_fake_brand_pack_contain_nothing_of_the_project_pack(self) -> None:
        projects = self.generate()
        found = texts(projects)
        self.assertEqual(
            set(found) >= {"carousel/index.html", "reel/index.html"}, True, sorted(found)
        )
        accent = next(
            line.split(":", 1)[1].strip()
            for line in PROJECT_TOKENS.read_text().splitlines()
            if line.strip().startswith("--color-accent:")
        )
        # Case-insensitive: nothing of the test brand pack, and nothing of the project the engine
        # was first written for (its name, its country, its data source).
        everything = "\n".join(found.values()).lower()
        for other in (
            "forgia",
            accent,
            'rx="6"',  # the square of the test mark
            "assets/presenter/",
            "auxio",
            "itali",
            "registro",
        ):
            with self.subTest(other):
                self.assertNotIn(other.lower(), everything)
        for format in ("carousel", "reel"):
            with self.subTest(format):
                self.assertFalse((projects / format / "assets/presenter").exists())
                fonts = sorted(p.name for p in (projects / format / "assets/fonts").iterdir())
                self.assertEqual(fonts, ["lanterna-grotesk.woff2", "lanterna-text.woff2"])

    def test_without_a_presenter_a_point_needs_no_pose_and_refuses_one(self) -> None:
        point = CATALOG["point"]
        slide = {"tag": "Luce", "title": "Si vede", "text": "Un fascio stretto."}
        self.assertEqual(point.problems_of(slide, Check("slide 2", {})), [])
        found = point.problems_of(dict(slide, pose="spiega"), Check("slide 2", {}))
        self.assertEqual(found, ["slide 2: the brand pack has no presenter, remove «pose»"])

    def test_the_projects_of_a_fake_brand_pack_show_its_name_mark_tokens_and_fonts(self) -> None:
        projects = self.generate()
        for format in ("carousel", "reel"):
            with self.subTest(format):
                page = (projects / format / "index.html").read_text()
                self.assertIn('<span class="display">Lanterna</span>', page)
                self.assertIn('<symbol id="mark" viewBox="0 0 10 10">', page)
                self.assertIn('<circle fill="var(--mark-fill)" cx="5" cy="5" r="4" />', page)
                self.assertIn("font-family: 'Lanterna Grotesk';", page)
                self.assertIn("url('assets/fonts/lanterna-text.woff2') format('woff2')", page)
                self.assertIn("#2a6fdb", (projects / format / "assets/tokens.css").read_text())
                self.assertIn(
                    "--font-display: 'Lanterna Grotesk', sans-serif;",
                    (projects / format / "assets/base.css").read_text(),
                )


class NoMarkTest(unittest.TestCase):
    """A brand pack without a mark: the brand slot of every block shows the name only."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        folder = write_fake_brand(self.root)
        (folder / "brand.toml").write_text(FAKE_TOML.replace('mark = "marca/segno.svg"\n', ""))
        (folder / "segno.svg").unlink()
        self.fake = brand.load(folder, self.root)
        patcher = mock.patch.object(brand, "current", lambda: self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    generate = FakeBrandTest.generate

    def test_the_brand_slot_shows_the_name_only_and_no_logo_is_drawn(self) -> None:
        projects = self.generate()
        for format in ("carousel", "reel"):
            with self.subTest(format):
                page = (projects / format / "index.html").read_text()
                self.assertIn(
                    '<div class="brand"><span class="display">Lanterna</span></div>', page
                )
                self.assertNotIn('<symbol id="mark"', page)
                self.assertNotIn("#mark", page)
                self.assertNotIn('class="ghost', page)
                self.assertNotIn("<svg", page)
                self.assertNotIn("The brand pack mark, drawn once", page)

    def test_the_blocks_that_draw_the_logo_as_a_ghost_draw_no_empty_svg(self) -> None:
        for kind, format in (("point", "reel"), ("who", "reel"), ("who", "carousel")):
            with self.subTest(kind=kind, format=format):
                self.assertNotIn("#mark", hyperframes.part({"kind": kind}, format))

    def test_a_logo_svg_with_other_attributes_or_a_title_goes_too(self) -> None:
        source = (
            '<section data-block="faro">\n'
            '  <svg class="ghost mark" data-x="1" role="img"><title>Logo</title>'
            '<use xlink:href="#mark"></use></svg>\n'
            '  <p>Testo <svg class="mark"><use href="#mark" /></svg>qui</p>\n'
            "</section>\n"
        )
        self.assertEqual(
            self.fake.unmarked(source),
            '<section data-block="faro">\n  <p>Testo qui</p>\n</section>\n',
        )

    def test_with_a_mark_nothing_is_removed(self) -> None:
        source = '<svg class="ghost mark"><use href="#mark" /></svg>\n'
        with_mark = brand.load(write_fake_brand(self.root / "altro"), self.root / "altro")
        self.assertEqual(with_mark.unmarked(source), source)


class FakeBrandBlocksTest(unittest.TestCase):
    """A brand pack that brings its own block and model: the engine composes them like its own."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        folder = write_fake_brand(self.root)
        write_fake_blocks(folder)
        self.fake = brand.load(folder, self.root)
        patcher = mock.patch.object(brand, "current", lambda: self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def generate(self) -> Path:
        content, out = self.root / "contenuti", self.root / "rese"
        (content / "faro").mkdir(parents=True)
        copy = {"hook": "Chi tiene acceso il faro? Uno solo. 💡", "keeper": "Marta"}
        (content / "faro/copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        with (
            mock.patch.object(render, "music", lambda *_: None),
            redirect_stdout(io.StringIO()),
        ):
            render.prepare("faro", content, out)
        return out / "faro"

    def test_the_block_of_the_brand_pack_is_in_the_catalog_with_the_engine_ones(self) -> None:
        self.assertIn("faro", CATALOG)
        self.assertIn("point", CATALOG)
        self.assertEqual(CATALOG["faro"].formats("hyperframes"), ("carousel", "reel"))
        self.assertEqual(CATALOG["faro"].folder, self.root / "marca/blocchi/faro")

    def test_a_post_without_format_uses_the_default_model_of_the_brand_pack(self) -> None:
        self.assertEqual(models.model_of({}).name, "vetrina")
        self.assertEqual([m.name for m in models.all_models()], ["vetrina", "explainer"])

    def test_the_model_and_the_block_of_the_brand_pack_are_composed_like_the_engine_ones(
        self,
    ) -> None:
        projects = self.generate()
        carousel = (projects / "carousel/index.html").read_text()
        self.assertIn('data-block="cover"', carousel)
        self.assertIn('<section data-block="faro" id="faro"', carousel)
        # Its CSS in the page, only in its slides; the brand and the post's variable.
        self.assertIn(':where([data-block="faro"]) {\n        .display {', carousel)
        self.assertEqual(carousel.count('<span class="display">Lanterna</span>'), 2)
        self.assertIn('data-var-text="keeper">Marta</h2>', carousel)
        self.assertIn('class="count">2/2<', carousel)
        reel = (projects / "reel/index.html").read_text()
        self.assertIn("blocks.faro = (scene) => {", reel)
        # The engine cover (3 seconds) and the lighthouse (2).
        self.assertRegex(reel, r'id="faro-scene"[^>]*data-start="3" data-duration="2"')
        self.assertRegex(reel, r'id="root"[^>]*data-duration="5"')

    def stop(self) -> str:
        """The line every command stops with, before reading its arguments (cli.ready)."""
        with self.assertRaises(SystemExit) as stop:
            cli.ready()
        return str(stop.exception)

    def test_a_block_with_its_templates_in_the_old_place_stops_every_command(self) -> None:
        block = self.root / "marca/blocchi/faro"
        for template in (block / "hyperframes").iterdir():
            template.rename(block / template.name)
        (block / "hyperframes").rmdir()
        self.assertEqual(
            self.stop(),
            f"{block}: the templates of the block «faro» (carousel.css, carousel.html, reel.html,"
            f" reel.js) are in the old place, move them into {block / 'hyperframes'}/",
        )

    def test_a_block_with_its_sounds_in_a_function_stops_every_command(self) -> None:
        init = self.root / "marca/blocchi/faro/__init__.py"
        old_style = '    sounds=lambda seconds: {"sfx-pop": seconds / 2},\n)'
        init.write_text(init.read_text().replace("\n)", "\n" + old_style))
        self.assertEqual(
            self.stop(),
            f"{init}: BLOCK.sounds of the block «faro» is a function, the old style: list its"
            " sounds there as Sound(...), and the times that follow the scene in offsets=",
        )

    def test_a_block_with_an_audio_in_its_template_stops_every_command(self) -> None:
        reel = self.root / "marca/blocchi/faro/hyperframes/reel.html"
        audio = (
            '  <audio id="sfx-pop" class="clip" data-start="0.4" data-duration="0.72"'
            ' data-track-index="6" src="assets/sfx/pop.mp3" data-volume="0.7"></audio>\n'
        )
        reel.write_text(reel.read_text().replace("</section>", audio + "</section>"))
        self.assertEqual(
            self.stop(),
            f"{reel}: the block «faro» has an <audio> in its template, the old style: declare the"
            " sound in BLOCK.sounds as Sound(...) and its track in hyperframes/reel.json",
        )

    def test_a_block_with_sounds_and_no_reel_json_stops_every_command(self) -> None:
        init = self.root / "marca/blocchi/faro/__init__.py"
        sounds = '    sounds=(Sound("sfx-pop", "assets/sfx/pop.mp3", 0.72, 0.7),),\n)'
        source = init.read_text().replace("import Block,", "import Block, Sound,")
        init.write_text(source.replace("\n)", "\n" + sounds))
        reel_json = self.root / "marca/blocchi/faro/hyperframes/reel.json"
        self.assertEqual(
            self.stop(),
            f"{reel_json}: missing, and the block «faro» has sounds (sfx-pop): give each its"
            ' HyperFrames track there, as {"sounds": {"<id>": {"track": <n>}}}',
        )

    def test_a_model_with_the_old_track_numbers_stops_every_command(self) -> None:
        model = self.root / "marca/modelli/vetrina.py"
        for old, fix in (
            (
                "music_track=4",
                "drop it, and write music_after_cuts=True if the music was on a track above"
                " that of the cuts (the explainer's 4)",
            ),
            ("cut_track=lambda n: 3 + 2 * n", "drop it, the Renderer places the cuts' whooshes"),
        ):
            with self.subTest(old):
                name = old.split("=")[0]
                model.write_text(SHOWCASE.replace("compose,\n", f"compose,\n    {old},\n"))
                models._pack_models.cache_clear()
                self.assertEqual(
                    self.stop(), f"{model}: Model({name}=…) is the old style, {name} is gone: {fix}"
                )

    def test_a_model_of_the_brand_pack_cannot_take_the_name_of_an_engine_model(self) -> None:
        model = self.root / "marca/modelli/vetrina.py"
        for name in ("explainer", "meme", "promo", "news-recap"):
            with self.subTest(name):
                model.write_text(SHOWCASE.replace('name="vetrina"', f'name="{name}"'))
                models._pack_models.cache_clear()
                self.assertEqual(self.stop(), f"{model}: «{name}» is already an engine model")
        models._pack_models.cache_clear()

    def test_a_block_of_the_brand_pack_cannot_take_the_name_of_an_engine_block(self) -> None:
        shutil.copytree(self.root / "marca/blocchi/faro", self.root / "marca/blocchi/point")
        with self.assertRaises(BrandError) as error:
            blocks.catalog_of(brand.load(self.root / "marca", self.root))
        self.assertIn("point", str(error.exception))


class LoadTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.folder = write_fake_brand(self.root)
        self.addCleanup(self.tmp.cleanup)

    def test_the_paths_of_the_brand_pack_are_relative_to_the_project(self) -> None:
        loaded = brand.load(self.folder, self.root)
        self.assertEqual(loaded.name, "Lanterna")
        self.assertEqual(loaded.tokens, self.root / "marca/colori.css")
        self.assertEqual(
            [font.file for font in loaded.fonts],
            [
                self.root / "marca/font/lanterna-grotesk.woff2",
                self.root / "marca/font/lanterna-text.woff2",
            ],
        )
        self.assertIsNone(loaded.presenter)
        self.assertIsNone(loaded.music)

    def test_without_brand_toml_the_error_names_the_file(self) -> None:
        (self.folder / "brand.toml").unlink()
        with self.assertRaises(BrandError) as error:
            brand.load(self.folder, self.root)
        self.assertIn(str(self.folder / "brand.toml"), str(error.exception))

    def test_a_missing_field_is_named_in_the_error(self) -> None:
        for line, field in (
            ('name = "Lanterna"\n', "identity.name"),
            ('tokens = "marca/colori.css"\n', "style.tokens"),
            ('family = "Lanterna Text"\n', "style.fonts.body.family"),
        ):
            with self.subTest(field):
                (self.folder / "brand.toml").write_text(FAKE_TOML.replace(line, ""))
                with self.assertRaises(BrandError) as error:
                    brand.load(self.folder, self.root)
                self.assertIn(field, str(error.exception))

    def test_the_mark_is_optional(self) -> None:
        for case, line in (("absent", ""), ("empty", 'mark = ""\n')):
            with self.subTest(case):
                (self.folder / "brand.toml").write_text(
                    FAKE_TOML.replace('mark = "marca/segno.svg"\n', line)
                )
                self.assertIsNone(brand.load(self.folder, self.root).mark)

    def test_a_declared_mark_that_is_missing_or_not_an_svg_with_a_viewbox_stops(self) -> None:
        mark = self.folder / "segno.svg"
        for case, content, message in (
            ("missing", None, f"{mark}: cannot be read (No such file or directory)"),
            (
                "no viewBox",
                "<svg><circle r='4' /></svg>",
                f"{mark}: the mark is an SVG with its viewBox",
            ),
        ):
            with self.subTest(case):
                mark.unlink(missing_ok=True)
                if content is not None:
                    mark.write_text(content)
                loaded = brand.load(self.folder, self.root)
                with self.assertRaises(BrandError) as error:
                    _ = loaded.symbol
                self.assertEqual(str(error.exception), message)

    def test_blocks_models_cover_art_and_fact_fields_are_optional(self) -> None:
        loaded = brand.load(self.folder, self.root)
        self.assertEqual(
            (loaded.blocks, loaded.models, loaded.default_model, loaded.closing, loaded.art),
            (None, None, None, None, None),
        )
        self.assertEqual(dict(loaded.facts), {})

    def test_the_folders_of_blocks_and_models_are_relative_to_the_project(self) -> None:
        extra = 'closing = "faro"\n\n[facts]\nplaces = "strings"\npoints = "points"\n'
        (self.folder / "brand.toml").write_text(FAKE_TOML + FAKE_BLOCKS + extra)
        loaded = brand.load(self.folder, self.root)
        self.assertEqual(loaded.blocks, self.root / "marca/blocchi")
        self.assertEqual(loaded.models, self.root / "marca/modelli")
        self.assertEqual((loaded.default_model, loaded.closing), ("vetrina", "faro"))
        self.assertEqual(dict(loaded.facts), {"places": "strings", "points": "points"})

    def test_a_wrong_fact_field_cover_art_or_folder_is_named_in_the_error(self) -> None:
        for table, field in (
            ('[facts]\nplaces = "luoghi"\n', "facts.places"),
            ('[facts]\nname = "string"\n', "facts.name"),
            ('[cover]\nart = "modulo_che_non_esiste"\n', "cover.art"),
            ('[cover]\nart = "json"\n', "cover.art"),
            ("[models]\nfolder = 3\n", "models.folder"),
        ):
            with self.subTest(field):
                (self.folder / "brand.toml").write_text(FAKE_TOML + table)
                with self.assertRaises(BrandError) as error:
                    brand.load(self.folder, self.root)
                self.assertIn(field, str(error.exception))

    def art_error(self, module: str, code: str | None = None) -> str:
        """The error of a cover.art that names `module`, with the folder «moduli» (where the
        module is, with `code`, if given) in front of sys.path, as python_path puts it."""
        importable(self, self.root / "moduli", module, code)
        (self.folder / "brand.toml").write_text(FAKE_TOML + f'[cover]\nart = "{module}"\n')
        with self.assertRaises(BrandError) as error:
            brand.load(self.folder, self.root)
        return str(error.exception)

    def test_a_cover_art_module_that_cannot_be_imported_names_the_folders_searched(self) -> None:
        message = self.art_error("modulo_che_non_esiste")
        self.assertIn(
            "cover.art is «modulo_che_non_esiste», a module that cannot be imported (No module "
            f"named 'modulo_che_non_esiste'); folders searched: {self.root / 'moduli'}, ",
            message,
        )
        self.assertIn(f", {sys.path[-1]}; ", message)
        self.assertIn(
            "a module of the project goes in a folder listed in python_path of reelforge.toml",
            message,
        )

    def test_the_current_folder_on_sys_path_is_named_among_the_folders_searched(self) -> None:
        self.enterContext(mock.patch.object(sys, "path", ["", *sys.path]))
        message = self.art_error("modulo_che_non_esiste")
        self.assertIn(
            f"folders searched: {self.root / 'moduli'}, the current folder, {sys.path[2]}, ",
            message,
        )

    def test_an_error_raised_inside_the_cover_art_module_still_shows(self) -> None:
        message = self.art_error("copertina_rotta", "import dipendenza_che_manca\n")
        self.assertIn("cover.art is «copertina_rotta», a module that cannot be imported", message)
        self.assertIn("No module named 'dipendenza_che_manca'", message)
        with self.assertRaisesRegex(RuntimeError, "la copertina si rompe"):
            self.art_error("copertina_guasta", 'raise RuntimeError("la copertina si rompe")\n')

    def test_a_presenter_role_must_be_one_of_its_poses(self) -> None:
        presenter = textwrap.dedent(
            """
            [presenter]
            folder = "marca/guida"
            base_outfit = "base"
            poses = ["saluta", "salta"]
            expressions = [["ride"]]

            [presenter.roles]
            greet = "saluta"
            celebrate = "vola"
            """
        )
        (self.folder / "brand.toml").write_text(FAKE_TOML + presenter)
        with self.assertRaises(BrandError) as error:
            brand.load(self.folder, self.root)
        self.assertIn("presenter.roles.celebrate", str(error.exception))
        self.assertIn("«vola»", str(error.exception))

    def talking(self, poses: str) -> None:
        """A brand pack whose presenter lists `poses` as the talking poses of «base»."""
        presenter = textwrap.dedent(
            f"""
            [presenter]
            folder = "marca/guida"
            base_outfit = "base"
            poses = ["saluta", "spiega", "indica"]

            [presenter.talking]
            base = {poses}
            """
        )
        (self.folder / "brand.toml").write_text(FAKE_TOML + presenter)

    def test_a_presenter_without_talking_poses_has_none(self) -> None:
        self.talking('["spiega"]')
        text = (self.folder / "brand.toml").read_text()
        (self.folder / "brand.toml").write_text(text.split("[presenter.talking]")[0])
        self.assertEqual(dict(brand.load(self.folder, self.root).presenter.talking), {})

    def test_the_talking_poses_of_an_outfit_with_their_fit_files(self) -> None:
        outfit = self.root / "marca/guida/base"
        outfit.mkdir(parents=True)
        for pose in ("spiega", "indica"):
            mouths = {"open": {"file": f"mouths/{pose}/open.png", "x": 1, "y": 1, "w": 2, "h": 1}}
            (outfit / f"mouth-fit-{pose}.json").write_text(json.dumps({"mouths": mouths}))
        self.talking('["spiega", "indica"]')
        loaded = brand.load(self.folder, self.root).presenter
        self.assertEqual(dict(loaded.talking), {"base": ("spiega", "indica")})

    def test_a_talking_pose_must_be_one_of_the_poses(self) -> None:
        self.talking('["vola"]')
        with self.assertRaises(BrandError) as error:
            brand.load(self.folder, self.root)
        self.assertIn(
            "presenter.talking.base is «vola», which is not among presenter.poses",
            str(error.exception),
        )
        self.assertNotIn("\n", str(error.exception))

    def test_a_talking_pose_without_its_fit_file_names_the_missing_file(self) -> None:
        self.talking('["spiega"]')
        with self.assertRaises(BrandError) as error:
            brand.load(self.folder, self.root)
        missing = self.root / "marca/guida/base/mouth-fit-spiega.json"
        self.assertIn(
            f"presenter.talking.base: «spiega» has no fit file {missing}", str(error.exception)
        )
        self.assertNotIn("\n", str(error.exception))

    def test_a_talking_pose_whose_fit_file_has_no_mouths_stops_the_load(self) -> None:
        # `reelforge eyelids` run before `reelforge mouths` writes a fit file with eyelids only.
        outfit = self.root / "marca/guida/base"
        outfit.mkdir(parents=True)
        fit = outfit / "mouth-fit-spiega.json"
        self.talking('["spiega"]')
        for content in ('{"pose": "spiega", "eyelids": {"file": "eyelids/spiega.png"}}', "no"):
            with self.subTest(content=content):
                fit.write_text(content)
                with self.assertRaises(BrandError) as error:
                    brand.load(self.folder, self.root)
                message = str(error.exception)
                self.assertIn(f"presenter.talking.base: «spiega» has no mouths in {fit}", message)
                self.assertIn("reelforge mouths", message)
                self.assertNotIn("\n", message)

    def test_talking_poses_are_a_table_of_lists_of_names(self) -> None:
        self.talking('"spiega"')
        with self.assertRaises(BrandError) as error:
            brand.load(self.folder, self.root)
        self.assertIn("presenter.talking.base is a list of names", str(error.exception))


if __name__ == "__main__":
    unittest.main()
