"""La configurazione del progetto (reelforge.toml, #403): il motore legge le cartelle solo da lì,
trovata risalendo dalla cartella corrente, e si ferma con un errore chiaro se manca o se manca un
campo, senza indovinare valori e senza scrivere niente.

I test della CLI lanciano `reelforge` in un processo a parte, da una sottocartella di un progetto
temporaneo con cartelle e stati diversi da quelli del progetto di prova: la configurazione si legge
una volta, all'avvio del comando, come la legge chi lo lancia a mano."""

import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from reelforge import paths
from reelforge.config import ConfigError, load

# La radice del repo, col reelforge.toml del progetto di prova, e il suo brand pack.
ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "tests" / "fixture" / "brand"
# Il post d'esempio della spiegazione (reelforge/examples/): testi e fatti di una spiegazione.
EXPLAINER = ROOT / "src" / "reelforge" / "examples" / "spiegazione"

VALID = """\
[folders]
content = "testi"
renders = "rese"
examples = "prove"
brand = "{brand}"

[states]
drafts = "da-rivedere"
approved = "pronti"
published = "usciti"

[page]
type = "educational"
formats = ["reel", "carousel", "image"]
"""


def files(folder: Path) -> set[Path]:
    """I file sotto `folder`, relativi a lui."""
    return {path.relative_to(folder) for path in folder.rglob("*") if path.is_file()}


class ProjectTest(unittest.TestCase):
    """Un progetto temporaneo con la sua configurazione e una sottocartella da cui partire."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.inside = self.root / "a" / "b"
        self.inside.mkdir(parents=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_config(self, text: str = VALID) -> None:
        (self.root / "reelforge.toml").write_text(text.format(brand=BRAND))


class LoadTest(ProjectTest):
    def test_the_config_is_found_from_a_subfolder_and_its_folders_are_relative_to_it(self) -> None:
        self.write_config()
        config = load(self.inside)
        self.assertEqual(config.root, self.root)
        self.assertEqual(
            (config.content, config.renders, config.examples, config.brand),
            (self.root / "testi", self.root / "rese", self.root / "prove", BRAND),
        )
        self.assertEqual(config.states, ("da-rivedere", "pronti", "usciti"))
        self.assertEqual(config.page_type, "educational")
        self.assertEqual(config.formats, ("reel", "carousel", "image"))

    def test_a_missing_config_says_which_file_and_from_where(self) -> None:
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn("reelforge.toml", str(error.exception))
        self.assertIn(str(self.inside), str(error.exception))

    def test_every_required_field_missing_is_named(self) -> None:
        fields = {
            "folders.content": 'content = "testi"\n',
            "folders.renders": 'renders = "rese"\n',
            "folders.examples": 'examples = "prove"\n',
            "folders.brand": f'brand = "{BRAND}"\n',
            "states.drafts": 'drafts = "da-rivedere"\n',
            "states.approved": 'approved = "pronti"\n',
            "states.published": 'published = "usciti"\n',
            "page.type": 'type = "educational"\n',
            "page.formats": 'formats = ["reel", "carousel", "image"]\n',
        }
        for field, line in fields.items():
            with self.subTest(field=field):
                self.write_config(VALID.format(brand=BRAND).replace(line, ""))
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn(field, str(error.exception))

    def test_wrong_values_are_refused_with_the_field_and_the_allowed_ones(self) -> None:
        wrong = {
            "page.type": ('type = "educational"', 'type = "news"'),
            "page.formats": ('formats = ["reel", "carousel", "image"]', 'formats = ["story"]'),
            "states.approved": ('approved = "pronti"', 'approved = "da-rivedere"'),
            "folders.renders": ('renders = "rese"', "renders = 3"),
        }
        for field, (line, replacement) in wrong.items():
            with self.subTest(field=field):
                self.write_config(VALID.format(brand=BRAND).replace(line, replacement))
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn(field, str(error.exception))

    def test_a_file_that_cannot_be_read_is_an_error_not_a_traceback(self) -> None:
        self.write_config()
        file = self.root / "reelforge.toml"
        denied = PermissionError(13, "Permission denied")
        with (
            mock.patch.object(Path, "read_text", side_effect=denied),
            self.assertRaises(ConfigError) as error,
        ):
            load(self.inside)
        self.assertEqual(
            str(error.exception), f"{file}: non si legge ([Errno 13] Permission denied)"
        )

    def test_the_reference_folder_is_optional_and_relative_to_the_config(self) -> None:
        self.write_config()
        self.assertIsNone(load(self.inside).reference)
        self.write_config(VALID.replace("[states]", 'reference = "copia"\n\n[states]'))
        self.assertEqual(load(self.inside).reference, self.root / "copia")
        self.write_config(VALID.replace("[states]", "reference = 3\n\n[states]"))
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn("folders.reference", str(error.exception))

    def test_a_file_that_is_not_toml_is_an_error_not_a_traceback(self) -> None:
        self.write_config("[folders\n")
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn("reelforge.toml", str(error.exception))


class ProjectConfigTest(unittest.TestCase):
    """La configurazione del progetto di prova, alla radice del repo, dà le sue cartelle."""

    def test_the_folders_and_states_of_the_test_project(self) -> None:
        config = load(ROOT)
        self.assertEqual(config.root, ROOT)
        self.assertEqual(
            (config.content, config.renders, config.examples, config.brand, config.reference),
            (
                ROOT / "tests/fixture/content",
                ROOT / "out",
                ROOT / "prove",
                BRAND,
                ROOT / "tests/riferimento",
            ),
        )
        self.assertEqual(config.states, ("bozze", "approvati", "pubblicati"))
        self.assertEqual(config.page_type, "educational")
        self.assertEqual(config.formats, ("reel", "carousel", "image"))

    def test_the_engine_reads_its_folders_from_the_config(self) -> None:
        self.assertEqual(
            (paths.CONTENT, paths.OUT, paths.EXAMPLES, paths.REFERENCE),
            (
                ROOT / "tests/fixture/content",
                ROOT / "out",
                ROOT / "prove",
                ROOT / "tests/riferimento",
            ),
        )
        self.assertEqual(paths.STATES, ("bozze", "approvati", "pubblicati"))


class CommandTest(ProjectTest):
    """`reelforge` lanciato da una sottocartella di un progetto temporaneo."""

    def write_config(self, text: str = VALID) -> None:
        """La configurazione col brand pack del progetto temporaneo: quello di prova, coi percorsi
        assoluti, perché sono relativi alla radice del progetto (brand.py)."""
        pack = self.root / "marca"
        pack.mkdir(exist_ok=True)
        toml = (BRAND / "brand.toml").read_text().replace('"tests/', f'"{ROOT}/tests/')
        (pack / "brand.toml").write_text(toml)
        # La voce di [texts] è relativa al brand pack (brand_texts.py), non alla radice.
        shutil.copy(BRAND / "voce.md", pack)
        (self.root / "reelforge.toml").write_text(text.format(brand="marca"))

    def build(self, *argv: str) -> subprocess.CompletedProcess:
        # I font segnaposto e niente musica, come il riferimento dell'anteprima (reference.py):
        # i font veri e ffmpeg non ci sono nella CI. I segnaposto stanno fuori dal progetto.
        fonts = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, fonts)
        code = textwrap.dedent(
            f"""
            from pathlib import Path
            from reelforge import cli
            from reelforge.reference import stand_ins
            # Come `reelforge`: configurazione e brand pack prima di tutto, poi il comando.
            cli.ready()
            with stand_ins(Path({fonts!r}) / "font"):
                cli.main({list(argv)!r})
            """
        )
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=self.inside,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def add_post(self, folder: Path) -> None:
        shutil.copytree(EXPLAINER, folder)

    def test_a_post_is_read_from_the_declared_state_and_filled_in_the_declared_renders(
        self,
    ) -> None:
        self.write_config()
        self.add_post(self.root / "testi" / "da-rivedere" / "prova")
        before = files(self.root)
        self.assertEqual(self.build("check", "prova").returncode, 0)
        done = self.build("fill", "prova")
        self.assertEqual(done.returncode, 0, done.stderr)
        written = files(self.root) - before
        self.assertTrue(written)
        self.assertEqual({path.parts[0] for path in written}, {"rese"})
        self.assertTrue((self.root / "rese" / "prova" / "reel" / "index.html").is_file())
        self.assertFalse((ROOT / "out" / "prova").exists())

    def test_an_example_is_read_and_filled_in_the_declared_examples(self) -> None:
        self.write_config()
        self.add_post(self.root / "prove" / "prova")
        before = files(self.root)
        done = self.build("fill", "prova", "--esempio")
        self.assertEqual(done.returncode, 0, done.stderr)
        written = files(self.root) - before
        self.assertTrue(written)
        self.assertEqual({path.parts[:2] for path in written}, {("prove", "prova")})

    def test_without_a_config_the_command_stops_with_a_clear_error_and_writes_nothing(
        self,
    ) -> None:
        self.add_post(self.root / "testi" / "da-rivedere" / "prova")
        before = files(self.root)
        done = self.build("fill", "prova")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("reelforge.toml", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(files(self.root), before)

    def test_with_an_incomplete_config_the_command_stops_with_a_clear_error_and_writes_nothing(
        self,
    ) -> None:
        self.write_config(VALID.replace('renders = "rese"\n', ""))
        self.add_post(self.root / "testi" / "da-rivedere" / "prova")
        before = files(self.root)
        done = self.build("fill", "prova")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("folders.renders", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(files(self.root), before)


POST_TYPES = """
[post_types.storia]
model = "startup"
facts_command = ["python3", "fonte.py", "--json"]

[post_types.tema]
model = "spiegazione"
facts_command = "python3 altra.py"

[post_types.libero]
model = "spiegazione"
"""


class PostTypesTest(ProjectTest):
    """I tipi di post (#404): ognuno col suo modello e, facoltativa, la fonte dei fatti."""

    def test_each_post_type_has_its_model_and_its_facts_command(self) -> None:
        self.write_config(VALID + POST_TYPES)
        types = load(self.inside).post_types
        self.assertEqual(list(types), ["storia", "tema", "libero"])
        self.assertEqual(types["storia"].model, "startup")
        self.assertEqual(types["storia"].facts_command, ("python3", "fonte.py", "--json"))
        # Una stringa si divide come la shell, senza passare dalla shell.
        self.assertEqual(types["tema"].facts_command, ("python3", "altra.py"))
        # Senza comando il post parte con i fatti vuoti.
        self.assertIsNone(types["libero"].facts_command)

    def test_without_post_types_none_is_declared(self) -> None:
        self.write_config()
        self.assertEqual(load(self.inside).post_types, {})

    def test_a_post_type_without_model_or_with_a_wrong_command_is_refused(self) -> None:
        command = 'facts_command = ["python3", "fonte.py", "--json"]'
        wrong = {
            "post_types.storia.model": ('model = "startup"', "model = 3"),
            "post_types.storia.facts_command": (command, 'facts_command = ["python3", 3]'),
        }
        for field, (line, replacement) in wrong.items():
            with self.subTest(field=field):
                self.write_config(VALID + POST_TYPES.replace(line, replacement, 1))
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn(field, str(error.exception))
        for empty in ("facts_command = []", 'facts_command = "  "'):
            with self.subTest(command=empty):
                self.write_config(VALID + POST_TYPES.replace(command, empty))
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn("post_types.storia.facts_command", str(error.exception))
        self.write_config(VALID + "[post_types]\nstoria = 3\n")
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn("post_types.storia", str(error.exception))

    def test_the_test_project_declares_the_explainer_without_source(self) -> None:
        types = load(ROOT).post_types
        self.assertEqual(set(types), {"spiegazione"})
        self.assertEqual(types["spiegazione"].model, "spiegazione")
        self.assertIsNone(types["spiegazione"].facts_command)
