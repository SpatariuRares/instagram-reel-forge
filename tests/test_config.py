"""The project configuration (reelforge.toml): the engine reads its folders only from there, found
by walking up from the current folder, and stops with a clear error if it is missing or a field
is missing, without guessing values and without writing anything.

The command-line tests run `reelforge` in a separate process, from a subfolder of a temporary
project with folders, states and content language different from those of the test project: the
configuration is read once, when the command starts, as whoever runs it by hand reads it."""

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

# The root of the repo, with the reelforge.toml of the test project, and its brand pack.
ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "tests" / "fixture" / "brand"
# The example post of the explainer (reelforge/examples/): texts and facts of an explainer.
EXPLAINER = ROOT / "src" / "reelforge" / "examples" / "spiegazione"

VALID = """\
[folders]
content = "posts"
renders = "built"
examples = "trials"
brand = "{brand}"

[states]
drafts = "to-review"
approved = "ready"
published = "out"

[page]
type = "educational"
language = "en"
formats = ["reel", "carousel", "image"]
"""


def files(folder: Path) -> set[Path]:
    """The files under `folder`, relative to it."""
    return {path.relative_to(folder) for path in folder.rglob("*") if path.is_file()}


class ProjectTest(unittest.TestCase):
    """A temporary project with its configuration and a subfolder to start from."""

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
            (self.root / "posts", self.root / "built", self.root / "trials", BRAND),
        )
        self.assertEqual(config.states, ("to-review", "ready", "out"))
        self.assertEqual(config.page_type, "educational")
        self.assertEqual(config.language, "en")
        self.assertEqual(config.formats, ("reel", "carousel", "image"))

    def test_a_missing_config_says_which_file_and_from_where(self) -> None:
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn("reelforge.toml", str(error.exception))
        self.assertIn(str(self.inside), str(error.exception))

    def test_every_required_field_missing_is_named(self) -> None:
        fields = {
            "folders.content": 'content = "posts"\n',
            "folders.renders": 'renders = "built"\n',
            "folders.examples": 'examples = "trials"\n',
            "folders.brand": f'brand = "{BRAND}"\n',
            "states.drafts": 'drafts = "to-review"\n',
            "states.approved": 'approved = "ready"\n',
            "states.published": 'published = "out"\n',
            "page.type": 'type = "educational"\n',
            "page.language": 'language = "en"\n',
            "page.formats": 'formats = ["reel", "carousel", "image"]\n',
        }
        for field, line in fields.items():
            with self.subTest(field=field):
                self.write_config(VALID.format(brand=BRAND).replace(line, ""))
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn(field, str(error.exception))

    def test_without_a_language_the_config_says_it_is_required(self) -> None:
        self.write_config(VALID.replace('language = "en"\n', ""))
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertEqual(
            str(error.exception),
            f"{self.root / 'reelforge.toml'}: page.language is missing (the language of the "
            "posts), a non-empty string",
        )

    def test_wrong_values_are_refused_with_the_field_and_the_allowed_ones(self) -> None:
        wrong = {
            "page.type": ('type = "educational"', 'type = "news"'),
            "page.language": ('language = "en"', 'language = "xx"'),
            "page.formats": ('formats = ["reel", "carousel", "image"]', 'formats = ["story"]'),
            "states.approved": ('approved = "ready"', 'approved = "to-review"'),
            "folders.renders": ('renders = "built"', "renders = 3"),
        }
        for field, (line, replacement) in wrong.items():
            with self.subTest(field=field):
                self.write_config(VALID.format(brand=BRAND).replace(line, replacement))
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn(field, str(error.exception))

    def test_an_unknown_language_names_the_known_ones(self) -> None:
        self.write_config(VALID.replace('language = "en"', 'language = "xx"'))
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn(
            "page.language is «xx», but the engine knows only it, en", str(error.exception)
        )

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
            str(error.exception), f"{file}: cannot be read ([Errno 13] Permission denied)"
        )

    def test_the_reference_folder_is_optional_and_relative_to_the_config(self) -> None:
        self.write_config()
        self.assertIsNone(load(self.inside).reference)
        self.write_config(VALID.replace("[states]", 'reference = "copy"\n\n[states]'))
        self.assertEqual(load(self.inside).reference, self.root / "copy")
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
    """The configuration of the test project, at the root of the repo, gives its folders."""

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
        self.assertEqual(config.language, "it")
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
    """`reelforge` run from a subfolder of a temporary project."""

    def write_config(self, text: str = VALID) -> None:
        """The configuration with the brand pack of the temporary project: the test one, with
        absolute paths, because they are relative to the project root (brand.py)."""
        pack = self.root / "pack"
        pack.mkdir(exist_ok=True)
        toml = (BRAND / "brand.toml").read_text().replace('"tests/', f'"{ROOT}/tests/')
        (pack / "brand.toml").write_text(toml)
        # The voice of [texts] is relative to the brand pack (brand_texts.py), not to the root.
        shutil.copy(BRAND / "voce.md", pack)
        (self.root / "reelforge.toml").write_text(text.format(brand="pack"))

    def build(self, *argv: str) -> subprocess.CompletedProcess:
        # Stand-in fonts and no music, like the reference of the preview (reference.py): the real
        # fonts and ffmpeg are not in the CI. The stand-ins live outside the project.
        fonts = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, fonts)
        code = textwrap.dedent(
            f"""
            from pathlib import Path
            from reelforge import cli
            from reelforge.reference import stand_ins
            # Like `reelforge`: configuration and brand pack first, then the command.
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
        self.add_post(self.root / "posts" / "to-review" / "trial")
        before = files(self.root)
        self.assertEqual(self.build("check", "trial").returncode, 0)
        done = self.build("fill", "trial")
        self.assertEqual(done.returncode, 0, done.stderr)
        written = files(self.root) - before
        self.assertTrue(written)
        self.assertEqual({path.parts[0] for path in written}, {"built"})
        page = self.root / "built" / "trial" / "reel" / "index.html"
        # The project is in English: so are the fixed texts of its posts.
        self.assertIn('<html lang="en"', page.read_text())
        self.assertFalse((ROOT / "out" / "trial").exists())

    def test_an_example_is_read_and_filled_in_the_declared_examples(self) -> None:
        self.write_config()
        self.add_post(self.root / "trials" / "trial")
        before = files(self.root)
        # `--esempio` is the spelling of the first release, still accepted.
        for option in ("--example", "--esempio"):
            with self.subTest(option=option):
                shutil.rmtree(self.root / "trials" / "trial" / "reel", ignore_errors=True)
                done = self.build("fill", "trial", option)
                self.assertEqual(done.returncode, 0, done.stderr)
                written = files(self.root) - before
                self.assertTrue(written)
                self.assertEqual({path.parts[:2] for path in written}, {("trials", "trial")})
                self.assertTrue((self.root / "trials" / "trial" / "reel" / "index.html").is_file())

    def test_without_a_config_the_command_stops_with_a_clear_error_and_writes_nothing(
        self,
    ) -> None:
        self.add_post(self.root / "posts" / "to-review" / "trial")
        before = files(self.root)
        done = self.build("fill", "trial")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("reelforge.toml", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(files(self.root), before)

    def test_with_an_incomplete_config_the_command_stops_with_a_clear_error_and_writes_nothing(
        self,
    ) -> None:
        self.write_config(VALID.replace('renders = "built"\n', ""))
        self.add_post(self.root / "posts" / "to-review" / "trial")
        before = files(self.root)
        done = self.build("fill", "trial")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("folders.renders", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(files(self.root), before)


POST_TYPES = """
[post_types.story]
model = "startup"
facts_command = ["python3", "source.py", "--json"]

[post_types.topic]
model = "spiegazione"
facts_command = "python3 other.py"

[post_types.free]
model = "spiegazione"
"""


class PostTypesTest(ProjectTest):
    """The post types: each with its model and, optionally, the source of the facts."""

    def test_each_post_type_has_its_model_and_its_facts_command(self) -> None:
        self.write_config(VALID + POST_TYPES)
        types = load(self.inside).post_types
        self.assertEqual(list(types), ["story", "topic", "free"])
        self.assertEqual(types["story"].model, "startup")
        self.assertEqual(types["story"].facts_command, ("python3", "source.py", "--json"))
        # A string is split like the shell does, without going through the shell.
        self.assertEqual(types["topic"].facts_command, ("python3", "other.py"))
        # Without a command the post starts with empty facts.
        self.assertIsNone(types["free"].facts_command)

    def test_without_post_types_none_is_declared(self) -> None:
        self.write_config()
        self.assertEqual(load(self.inside).post_types, {})

    def test_a_post_type_without_model_or_with_a_wrong_command_is_refused(self) -> None:
        command = 'facts_command = ["python3", "source.py", "--json"]'
        wrong = {
            "post_types.story.model": ('model = "startup"', "model = 3"),
            "post_types.story.facts_command": (command, 'facts_command = ["python3", 3]'),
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
                self.assertIn("post_types.story.facts_command", str(error.exception))
        self.write_config(VALID + "[post_types]\nstory = 3\n")
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn("post_types.story", str(error.exception))

    def test_the_test_project_declares_the_explainer_without_source(self) -> None:
        types = load(ROOT).post_types
        self.assertEqual(set(types), {"spiegazione"})
        self.assertEqual(types["spiegazione"].model, "spiegazione")
        self.assertIsNone(types["spiegazione"].facts_command)


# The Providers a project gets when it chooses none.
DEFAULT_PROVIDERS = {
    "speech": "elevenlabs",
    "transcription": "openai-compatible",
    "images": "codex",
    "renderer": "hyperframes",
}


class ProvidersTest(ProjectTest):
    """The Providers: one per kind of work, from the optional [providers] table."""

    def test_without_the_table_or_a_kind_each_kind_takes_its_default(self) -> None:
        self.write_config()
        self.assertEqual(load(self.inside).providers, DEFAULT_PROVIDERS)
        self.write_config(VALID + '\n[providers]\nimages = "openai-compatible"\n')
        self.assertEqual(
            load(self.inside).providers, {**DEFAULT_PROVIDERS, "images": "openai-compatible"}
        )

    def test_the_table_chooses_the_provider_of_each_kind(self) -> None:
        self.write_config(
            VALID
            + textwrap.dedent(
                """
                [providers]
                speech = "openai-compatible"
                transcription = "openai-compatible"
                images = "openai-compatible"
                renderer = "hyperframes"
                """
            )
        )
        self.assertEqual(
            load(self.inside).providers,
            {
                "speech": "openai-compatible",
                "transcription": "openai-compatible",
                "images": "openai-compatible",
                "renderer": "hyperframes",
            },
        )

    def test_an_unknown_kind_is_refused_with_the_known_kinds(self) -> None:
        self.write_config(VALID + '\n[providers]\nvideo = "hyperframes"\n')
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertEqual(
            str(error.exception),
            f"{self.root / 'reelforge.toml'}: providers.video is not a kind of Provider: the "
            "kinds are speech, transcription, images, renderer",
        )
        # A value in place of the table has no kinds either.
        self.write_config('providers = "elevenlabs"\n' + VALID)
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertEqual(
            str(error.exception),
            f"{self.root / 'reelforge.toml'}: providers is a table of Providers by kind: the "
            "kinds are speech, transcription, images, renderer",
        )

    def test_an_unknown_name_is_refused_with_the_names_of_its_kind(self) -> None:
        for written, shown in (('"google"', "google"), ("3", "3")):
            with self.subTest(value=written):
                self.write_config(VALID + f"\n[providers]\nspeech = {written}\n")
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertEqual(
                    str(error.exception),
                    f"{self.root / 'reelforge.toml'}: providers.speech is «{shown}», but the "
                    "engine knows only elevenlabs, openai-compatible",
                )
