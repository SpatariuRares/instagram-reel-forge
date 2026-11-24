"""Il brand pack (#406): brand.toml nella cartella del brand dice nome e marchio, il file dei token,
i font e i suoni, e la presentatrice, che è facoltativa. I progetti generati prendono da lì tutto
quello che è del marchio: con un brand pack finto (altri token, altro nome, nessuna presentatrice)
non resta niente di Auxio.

I percorsi del brand pack sono relativi alla radice del progetto; qui un progetto temporaneo, con i
file finti scritti dal test. Niente rete, niente HyperFrames, niente musica."""

import io
import json
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from auxio_social import brand, render
from auxio_social.brand import BrandError
from blocks import CATALOG, Check

SOCIAL = Path(__file__).resolve().parent.parent
AUXIO_TOKENS = SOCIAL.parent / "frontend/src/design-system/tokens.css"

FAKE_TOML = """\
[identity]
name = "Lanterna"
mark = "marca/segno.svg"

[style]
tokens = "marca/colori.css"
sfx = "marca/suoni"

[style.fonts.display]
family = "Lanterna Grotesk"
file = "marca/font/lanterna-grotesk.woff2"
weight = "300 800"

[style.fonts.body]
family = "Lanterna Text"
file = "marca/font/lanterna-text.woff2"
weight = "400"
"""
FAKE_MARK = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">
  <circle fill="var(--mark-fill)" cx="5" cy="5" r="4" />
</svg>
"""
FAKE_TOKENS = """\
:root {
  --color-accent: #2a6fdb;
  --color-bg: #fefefe;
  --font-display: 'Lanterna Grotesk', serif;
}
"""
# Una spiegazione senza pose: il brand pack finto non ha la presentatrice.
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


def write_fake_brand(root: Path) -> Path:
    """Un brand pack finto in `root/marca`, coi suoi file; restituisce la cartella."""
    folder = root / "marca"
    (folder / "font").mkdir(parents=True)
    (folder / "suoni").mkdir()
    (folder / "brand.toml").write_text(FAKE_TOML)
    (folder / "segno.svg").write_text(FAKE_MARK)
    (folder / "colori.css").write_text(FAKE_TOKENS)
    (folder / "font/lanterna-grotesk.woff2").write_bytes(b"grotesk")
    (folder / "font/lanterna-text.woff2").write_bytes(b"text")
    (folder / "suoni/pop.mp3").write_bytes(b"pop")
    return folder


def texts(folder: Path) -> dict[str, str]:
    """I file di testo dei progetti, per nome relativo."""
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

    def test_the_projects_of_a_fake_brand_pack_contain_nothing_of_auxio(self) -> None:
        projects = self.generate()
        found = texts(projects)
        self.assertEqual(
            set(found) >= {"carousel/index.html", "reel/index.html"}, True, sorted(found)
        )
        accent = next(
            line.split(":", 1)[1].strip()
            for line in AUXIO_TOKENS.read_text().splitlines()
            if line.strip().startswith("--color-accent:")
        )
        everything = "\n".join(found.values())
        for auxio in (
            "Auxio",
            "Mona Sans",
            "Wix Madefor",
            accent,
            "M604.4",  # il contorno del marchio di Auxio
            "assets/presenter/",
        ):
            with self.subTest(auxio):
                self.assertNotIn(auxio, everything)
        for format in ("carousel", "reel"):
            with self.subTest(format):
                self.assertFalse((projects / format / "assets/presenter").exists())
                fonts = sorted(p.name for p in (projects / format / "assets/fonts").iterdir())
                self.assertEqual(fonts, ["lanterna-grotesk.woff2", "lanterna-text.woff2"])

    def test_without_a_presenter_a_point_needs_no_pose_and_refuses_one(self) -> None:
        point = CATALOG["punto"]
        slide = {"tag": "Luce", "title": "Si vede", "text": "Un fascio stretto."}
        self.assertEqual(point.problems_of(slide, Check("slide 2", {})), [])
        found = point.problems_of(dict(slide, pose="spiega"), Check("slide 2", {}))
        self.assertEqual(found, ["slide 2: il brand pack non ha la presentatrice, togli «pose»"])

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


if __name__ == "__main__":
    unittest.main()
