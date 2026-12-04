"""A single-image post through the CLI and its selected Renderer."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import brand, compose, paths, renderer

from .examples import run_cli, write_fake_brand
from .test_brand import EXPLAINER, SHOWCASE, write_fake_blocks
from .test_meme import COPY, write_meme
from .test_promo import COPY as PROMO_COPY
from .test_promo import FACTS as PROMO_FACTS
from .test_renderer import FakeRenderer


def post(content: Path, name: str, copy: dict, facts: dict | None = None) -> Path:
    folder = content / name
    folder.mkdir(parents=True)
    (folder / "copy.json").write_text(json.dumps(copy))
    if facts is not None:
        (folder / "facts.json").write_text(json.dumps(facts))
    return folder


def pack_with_model(root: Path, model: str) -> Path:
    pack = write_fake_brand(root)
    write_fake_blocks(pack)
    (pack / "modelli/vetrina.py").write_text(model)
    return pack


class ImagePlanTest(unittest.TestCase):
    def test_the_frame_keeps_its_block_and_nested_data_across_adapter_calls(self) -> None:
        model_slide = {"kind": "point", "items": [["✅", "The original"]]}
        expected = {"kind": "point", "items": [["✅", "The original"]]}
        plan = compose.image_plan(model_slide)

        model_slide["kind"] = "number"
        model_slide["items"][0][1] = "Changed by the model"
        with self.subTest(source="model"):
            self.assertEqual((plan.block, plan.seconds, plan.slide), ("point", 1, expected))

        adapter_slide = plan.slide
        self.assertIsInstance(adapter_slide, dict)
        adapter_slide["kind"] = "image"
        adapter_slide["items"][0].append("Changed by the Renderer")
        with self.subTest(source="renderer"):
            self.assertEqual((plan.block, plan.seconds, plan.slide), ("point", 1, expected))


class ImageCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        FakeRenderer.calls = []
        self.enterContext(mock.patch.dict(renderer.ADAPTERS, {"hyperframes": FakeRenderer}))
        self.enterContext(
            mock.patch("subprocess.run", side_effect=AssertionError("external binary"))
        )

    def render(self, name: str, piece: str = "image") -> tuple[str, object]:
        return run_cli(
            "render",
            name,
            piece,
            f"--content={self.root / 'content'}",
            f"--out={self.root / 'out'}",
        )

    def test_engine_models_without_an_image_use_their_first_carousel_slide(self) -> None:
        content = self.root / "content"
        post(content, "promo", PROMO_COPY, PROMO_FACTS)
        shutil.copytree(paths.PREVIEW / "explainer", content / "explainer")
        for name in ("explainer", "promo"):
            with self.subTest(name):
                _, code = self.render(name)
                self.assertEqual(code, 0)
                self.assertEqual(FakeRenderer.calls[-1][2].slide, {"kind": "cover"})
                self.assertEqual(
                    (self.root / "out" / name / "image.jpg").read_bytes(), b"single frame"
                )

    def test_old_brand_models_keep_their_first_slide_or_can_explicitly_pick_an_image(self) -> None:
        post(self.root / "content", "faro", {"hook": "Il faro. 💡", "keeper": "Marta"})
        override = SHOWCASE.replace(
            "    compose=compose,", "    image=lambda post: {'kind': 'faro'},\n    compose=compose,"
        )
        for model, expected in ((SHOWCASE, "cover"), (override, "faro")):
            with self.subTest(expected), tempfile.TemporaryDirectory(dir=self.root) as tmp:
                root = Path(tmp)
                pack = brand.load(pack_with_model(root, model), root)
                with mock.patch.object(brand, "current", return_value=pack):
                    _, code = self.render("faro")
                self.assertEqual(code, 0)
                self.assertEqual(FakeRenderer.calls[-1][2].slide, {"kind": expected})
                self.assertEqual((self.root / "out/faro/image.jpg").read_bytes(), b"single frame")

    def test_a_model_without_an_image_or_a_carousel_slide_stops_without_output(self) -> None:
        post(self.root / "content", "faro", {"hook": "Il faro. 💡", "keeper": "Marta"})
        model = SHOWCASE.replace(
            "carousel=lambda post: [dict(slide) for slide in SLIDES]", "carousel=lambda post: []"
        )
        pack = brand.load(pack_with_model(self.root, model), self.root)
        with mock.patch.object(brand, "current", return_value=pack):
            printed, code = self.render("faro")
        self.assertEqual(
            (printed, code), ("", "vetrina: the model does not produce a slide for image")
        )
        self.assertEqual(FakeRenderer.calls, [])
        self.assertFalse((self.root / "out/faro").exists())

    def test_rendering_carousel_still_replaces_old_slides_but_keeps_the_image(self) -> None:
        content = self.root / "content"
        content.mkdir()
        write_meme(content, COPY)
        folder = self.root / "out/lunedi"
        folder.mkdir(parents=True)
        (folder / "post-9.jpg").write_bytes(b"old slide")
        (folder / "image.jpg").write_bytes(b"standalone")
        _, code = self.render("lunedi", "carousel")
        self.assertEqual(code, 0)
        self.assertEqual((folder / "post-1.jpg").read_text(), "slide 1")
        self.assertFalse((folder / "post-9.jpg").exists())
        self.assertEqual((folder / "image.jpg").read_bytes(), b"standalone")
        saved = json.loads((folder / "handoff.json").read_text())
        self.assertEqual(saved["image"], {"file": str(folder / "image.jpg")})

    def test_render_image_uses_the_meme_setup_and_picture_without_touching_siblings(self) -> None:
        for piece in ("image", "image"):
            with self.subTest(piece), tempfile.TemporaryDirectory(dir=self.root) as tmp:
                examples = Path(tmp)
                write_meme(examples, COPY)
                voices = examples / "lunedi/voices"
                voices.mkdir()
                (voices / "voice.wav").write_bytes(b"no timings; a reel would reject this")
                folder = examples / "lunedi"
                siblings = {"reel.mp4": b"reel", "post-1.jpg": b"slide", "caption.txt": b"caption"}
                for name, data in siblings.items():
                    (folder / name).write_bytes(data)
                (folder / "handoff.json").write_text("{}")
                (folder / "image.jpg").write_bytes(b"previous frame")
                FakeRenderer.calls = []
                with mock.patch.object(paths, "EXAMPLES", examples):
                    printed, code = run_cli("render", "lunedi", piece, "--example")

                project = folder / "image"
                self.assertEqual((printed, code), (f"{project}\n{folder}\n", 0))
                self.assertTrue(project.is_dir())
                self.assertEqual((folder / "image.jpg").read_bytes(), b"single frame")
                expected = compose.ImagePlan(
                    slide={"kind": "image", "image": "meme.png", "title": "Lunedì mattina"},
                    block="image",
                    seconds=1,
                    # What it stages is the plan's (tests/test_renderer.py).
                    sources=FakeRenderer.calls[0][2].sources,
                )
                self.assertEqual(
                    FakeRenderer.calls,
                    [
                        ("image", project, expected),
                        ("check", project, "lunedi/image"),
                        ("snapshot", project, expected),
                    ],
                )
                self.assertEqual(
                    {name: (folder / name).read_bytes() for name in siblings}, siblings
                )
                saved = json.loads((folder / "handoff.json").read_text())
                self.assertEqual((saved["post"], saved["handoff_version"]), ("lunedi", 1))
                self.assertEqual(saved["image"], {"file": str(folder / "image.jpg")})
                self.assertEqual(saved["reel"]["file"], str(folder / "reel.mp4"))
                self.assertEqual(saved["carousel"], {"files": [str(folder / "post-1.jpg")]})
                self.assertEqual(saved["caption_file"], str(folder / "caption.txt"))
                self.assertFalse((folder / "carousel").exists())
                self.assertFalse((folder / "reel").exists())


class HyperFramesImageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.content = self.root / "content"
        self.content.mkdir()
        write_meme(self.content, COPY)
        self.out = self.root / "out"
        self.folder = self.out / "lunedi"
        self.project = self.folder / "image"
        self.calls = []

    def cli(self) -> tuple[str, object]:
        return run_cli(
            "render", "lunedi", "image", f"--content={self.content}", f"--out={self.out}"
        )

    def run_command(self, command, **kwargs):
        self.calls.append(command)
        if command[3] == "snapshot":
            output = Path(command[-1])
            output.mkdir(parents=True, exist_ok=True)
            (output / "frame-0000.png").write_bytes(b"png")
        if command[0] == "ffmpeg":
            Path(command[-1]).write_bytes(b"jpeg")
        return mock.Mock(returncode=0, stdout='{"layout": {"findings": []}}')

    def test_hyperframes_checks_then_captures_halfway_and_converts_to_jpeg(self) -> None:
        with mock.patch("subprocess.run", side_effect=self.run_command):
            printed, code = self.cli()
        self.assertEqual((printed, code), (f"{self.project}\n{self.folder}\n", 0))
        command = ["npx", "--yes", "hyperframes@0.8.204"]
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.calls[0], [*command, "check", "--json"])
        self.assertEqual(
            self.calls[1][:-1], [*command, "snapshot", "--at", "0.5", "--no-end", "--output"]
        )
        png = Path(self.calls[1][-1]) / "frame-0000.png"
        jpg = png.with_suffix(".jpg")
        self.assertEqual(
            self.calls[2],
            ["ffmpeg", "-loglevel", "error", "-y", "-i", str(png), "-q:v", "2", str(jpg)],
        )
        self.assertEqual((self.folder / "image.jpg").read_bytes(), b"jpeg")
        self.assertEqual((self.project / "assets/illustrations/meme.png").read_bytes(), b"\x89PNG")

    def test_layout_warnings_and_errors_stop_before_a_snapshot(self) -> None:
        for severity in ("warning", "error"):
            with self.subTest(severity):
                report = {
                    "layout": {
                        "findings": [
                            {
                                "severity": severity,
                                "time": 0.5,
                                "selector": ".title",
                                "message": "clipped",
                            }
                        ]
                    }
                }
                result = mock.Mock(returncode=0, stdout=json.dumps(report))
                with mock.patch("subprocess.run", return_value=result) as run:
                    _, code = self.cli()
                self.assertEqual(
                    code, "lunedi/image: something goes out of its box\n0.5 s, .title: clipped"
                )
                run.assert_called_once()
                self.assertFalse((self.folder / "image.jpg").exists())
                self.assertFalse((self.folder / "handoff.json").exists())

    def test_the_image_page_keeps_the_brand_and_sticker_without_carousel_chrome(self) -> None:
        pack = brand.load(write_fake_brand(self.root), self.root)
        post(self.content, "faro", EXPLAINER)
        illustrated = EXPLAINER | {
            "slides": [{"kind": "image", "image": "meme.png", "title": "Il faro"}]
        }
        (post(self.content, "illustrated", illustrated) / "meme.png").write_bytes(b"png")
        with (
            mock.patch.object(brand, "current", return_value=pack),
            mock.patch("subprocess.run", side_effect=self.run_command),
        ):
            for name in ("faro", "illustrated"):
                _, code = run_cli(
                    "render", name, "image", f"--content={self.content}", f"--out={self.out}"
                )
                self.assertEqual(code, 0)
        project = self.out / "faro/image"
        cover = (project / "index.html").read_text()
        image = (self.out / "illustrated/image/index.html").read_text()
        self.assertIn("#2a6fdb", (project / "assets/tokens.css").read_text())
        self.assertIn('<symbol id="mark" viewBox="0 0 10 10">', cover)
        self.assertIn("font-family: 'Lanterna Grotesk';", cover)
        self.assertIn("Perché il faro gira? Tre risposte brevi.", cover)
        self.assertIn('class="sticker"', cover)
        self.assertIn('class="foot"><span', image)
        self.assertIn("Il faro", image)
        for page in (cover, image):
            self.assertIn('data-width="1080" data-height="1350"', page)
            self.assertEqual(page.count("<section "), 1)
            self.assertNotIn("<audio", page)
            self.assertIn(".count,\n      .swipe {\n        display: none !important;", page)
            self.assertIn(".foot:has(> .swipe) {\n        justify-content: flex-end;", page)
            self.assertIn(
                ".foot:has(> :is(.count, .swipe)):not(:has(> :not(.count, .swipe))) {", page
            )

    def branded_image(self) -> tuple[str, object]:
        return run_cli("render", "faro", "image", f"--content={self.content}", f"--out={self.out}")

    def brand_pack(self, root: Path) -> Path:
        model = SHOWCASE.replace(
            "    compose=compose,", "    image=lambda post: {'kind': 'faro'},\n    compose=compose,"
        )
        return pack_with_model(root, model)

    def test_image_html_and_css_prefer_overrides_and_fall_back_independently(self) -> None:
        post(self.content, "faro", {"hook": "Il faro. 💡", "keeper": "Marta"})
        for suffix in ("html", "css"):
            with self.subTest(suffix), tempfile.TemporaryDirectory(dir=self.root) as tmp:
                root = Path(tmp)
                pack = self.brand_pack(root)
                block = pack / "blocchi/faro"
                templates = block / "hyperframes"
                if suffix == "html":
                    html = (templates / "carousel.html").read_text()
                    html = html.replace('id="faro"', 'id="image-faro"').replace(
                        'data-start="0" data-duration="1"', 'data-duration="2" data-start="3"'
                    )
                    (templates / "image.html").write_text(html)
                else:
                    (templates / "image.css").write_text(".display { letter-spacing: 0.12em; }\n")
                source = (block / "__init__.py").read_text()
                (block / "__init__.py").write_text(
                    source.replace(
                        "    name=",
                        '    fill=lambda source, slide, fill: {"carousel": source}[fill.format],\n'
                        "    name=",
                    )
                )
                with (
                    mock.patch.object(brand, "current", return_value=brand.load(pack, root)),
                    mock.patch("subprocess.run", side_effect=self.run_command),
                ):
                    _, code = self.branded_image()
                self.assertEqual(code, 0)
                image = (self.out / "faro/image/index.html").read_text()
                self.assertIn('data-var-text="keeper">Marta</h2>', image)
                section = image.split("<section", 1)[1].split(">", 1)[0]
                self.assertIn('data-start="0"', section)
                self.assertIn('data-duration="1"', section)
                self.assertIn('id="image-faro"' if suffix == "html" else 'id="faro"', image)
                self.assertIn(f"letter-spacing: {'0.12em' if suffix == 'css' else '0.02em'}", image)
                self.assertNotIn(
                    f"letter-spacing: {'0.02em' if suffix == 'css' else '0.12em'}", image
                )

    def test_image_times_the_brand_blocks_root_without_touching_its_children(self) -> None:
        post(self.content, "faro", {"hook": "Il faro. 💡", "keeper": "Marta"})
        pack = self.brand_pack(self.root)
        template = pack / "blocchi/faro/hyperframes/image.html"
        template.write_text(
            '<!-- <article data-block="faro" data-start="8" data-duration="9"> -->\n'
            "<article data-block = 'faro' class='slide clip' id='frame' "
            """title='a > b and data-start="9"' data-start = "3" data-duration = '2' """
            'data-track-index="0">\n'
            '  <section data-start="3" data-duration="2">A nested element</section>\n'
            "</article>\n"
        )
        with (
            mock.patch.object(brand, "current", return_value=brand.load(pack, self.root)),
            mock.patch("subprocess.run", side_effect=self.run_command),
        ):
            printed, code = self.branded_image()
        project = self.out / "faro/image"
        self.assertEqual((printed, code), (f"{project}\n{project.parent}\n", 0))
        image = (project / "index.html").read_text()
        self.assertIn(
            '<!-- <article data-block="faro" data-start="8" data-duration="9"> -->', image
        )
        self.assertIn(
            "<article data-block = 'faro' class='slide clip' id='frame' "
            """title='a > b and data-start="9"' data-start = "0" data-duration = '1' """
            'data-track-index="0">',
            image,
        )
        self.assertIn('<section data-start="3" data-duration="2">A nested element</section>', image)
        self.assertEqual(self.calls[1][5:7], ["0.5", "--no-end"])

    def test_image_times_a_legacy_unmarked_section(self) -> None:
        post(self.content, "faro", {"hook": "Il faro. 💡", "keeper": "Marta"})
        pack = self.brand_pack(self.root)
        template = pack / "blocchi/faro/hyperframes/image.html"
        template.write_text(
            '<!-- <section data-start="8" data-duration="9"> -->\n'
            '<section class="slide clip" id="legacy" data-start = "3" data-duration = "2">\n'
            '  <section data-start="3" data-duration="2">A nested element</section>\n'
            "</section>\n"
        )
        with (
            mock.patch.object(brand, "current", return_value=brand.load(pack, self.root)),
            mock.patch("subprocess.run", side_effect=self.run_command),
        ):
            printed, code = self.branded_image()
        project = self.out / "faro/image"
        self.assertEqual((printed, code), (f"{project}\n{project.parent}\n", 0))
        image = (project / "index.html").read_text()
        self.assertIn('<!-- <section data-start="8" data-duration="9"> -->', image)
        self.assertIn(
            '<section class="slide clip" id="legacy" data-start = "0" data-duration = "1">',
            image,
        )
        self.assertIn('<section data-start="3" data-duration="2">A nested element</section>', image)
        self.assertEqual(self.calls[1][5:7], ["0.5", "--no-end"])

    def test_image_does_not_retime_a_section_nested_in_another_block(self) -> None:
        post(self.content, "faro", {"hook": "Il faro. 💡", "keeper": "Marta"})
        pack = self.brand_pack(self.root)
        nested = '<section data-start="3" data-duration="2">Child</section>'
        template = pack / "blocchi/faro/hyperframes/image.html"
        template.write_text(f'<article data-block="other">{nested}</article>')
        with (
            mock.patch.object(brand, "current", return_value=brand.load(pack, self.root)),
            mock.patch("subprocess.run", side_effect=self.run_command),
        ):
            printed, code = self.branded_image()
        project = self.out / "faro/image"
        self.assertEqual((printed, code), (f"{project}\n{project.parent}\n", 0))
        self.assertIn(nested, (project / "index.html").read_text())

    def test_old_image_templates_and_audio_in_image_html_are_rejected(self) -> None:
        for relative, message in (
            (
                "image.css",
                "the templates of the block «faro» (image.css) are in the old place",
            ),
            ("hyperframes/image.html", "the block «faro» has an <audio> in its template"),
        ):
            with self.subTest(relative), tempfile.TemporaryDirectory(dir=self.root) as tmp:
                root = Path(tmp)
                pack = self.brand_pack(root)
                path = pack / "blocchi/faro" / relative
                path.write_text("<audio></audio>")
                with mock.patch.object(brand, "current", return_value=brand.load(pack, root)):
                    printed, code = self.branded_image()
                self.assertEqual(printed, "")
                self.assertIn(str(path.parent if relative == "image.css" else path), code)
                self.assertIn(message, code)
                self.assertNotIn("\n", code)
                self.assertFalse(self.out.exists())
