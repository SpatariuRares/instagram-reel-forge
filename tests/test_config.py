"""The project configuration (reelforge.toml): the engine reads its folders only from there, found
by walking up from the current folder, and stops with a clear error if it is missing or a field
is missing, without guessing values and without writing anything.

The command-line tests run `reelforge` in a separate process, from a subfolder of a temporary
project with folders, states and content language different from those of the test project: the
configuration is read once, when the command starts, as whoever runs it by hand reads it."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from reelforge import paths
from reelforge.config import ConfigError, add_python_path, joined, load

from .examples import name_fake_modules, write_fake_modules

# The root of the repo, with the reelforge.toml of the test project, and its brand pack.
ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "tests" / "fixture" / "brand"
# The example post of the explainer (reelforge/examples/): texts and facts of an explainer.
EXPLAINER = ROOT / "src" / "reelforge" / "examples" / "explainer"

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


class PythonPathTest(ProjectTest):
    """python_path: the folders of the brand pack modules, relative to the config, only those
    listed."""

    def write_config(self, text: str = VALID, python_path: str | None = None) -> None:
        line = f"python_path = {python_path}\n\n" if python_path is not None else ""
        super().write_config(line + text)

    def test_without_python_path_no_folder_is_added(self) -> None:
        self.write_config()
        self.assertEqual(load(self.inside).python_path, ())

    def test_the_folders_are_relative_to_the_config_in_the_order_given(self) -> None:
        for name in ("social", "lib"):
            (self.root / name).mkdir()
        self.write_config(python_path='["social", "lib"]')
        self.assertEqual(load(self.inside).python_path, (self.root / "social", self.root / "lib"))

    def test_a_malformed_python_path_is_refused_with_its_name(self) -> None:
        for value in ('"social"', '[""]', "[3]", '["social", " "]'):
            with self.subTest(value=value):
                (self.root / "social").mkdir(exist_ok=True)
                self.write_config(python_path=value)
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn("python_path", str(error.exception))

    def test_a_missing_folder_is_refused_with_the_key_and_the_folder(self) -> None:
        (self.root / "social").mkdir()
        self.write_config(python_path='["social", "nowhere"]')
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn("python_path", str(error.exception))
        self.assertIn("nowhere", str(error.exception))
        self.assertIn(str(self.root / "nowhere"), str(error.exception))

    def test_the_folders_go_in_front_of_sys_path_in_their_order(self) -> None:
        for name in ("social", "lib"):
            (self.root / name).mkdir()
        self.write_config(python_path='["social", "lib"]')
        before = list(sys.path)
        self.enterContext(mock.patch.object(sys, "path", list(before)))
        add_python_path(load(self.inside))
        self.assertEqual(sys.path, [str(self.root / "social"), str(self.root / "lib"), *before])
        # Twice is like once: a folder already on sys.path is not added again.
        add_python_path(load(self.inside))
        self.assertEqual(sys.path, [str(self.root / "social"), str(self.root / "lib"), *before])

    def test_a_folder_already_on_sys_path_moves_to_the_front_in_its_place(self) -> None:
        for name in ("social", "lib"):
            (self.root / name).mkdir()
        self.write_config(python_path='["social", "lib"]')
        before = list(sys.path)
        self.enterContext(mock.patch.object(sys, "path", [before[0], str(self.root / "lib")]))
        add_python_path(load(self.inside))
        self.assertEqual(sys.path, [str(self.root / "social"), str(self.root / "lib"), before[0]])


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
                ROOT / "tests/riferimento/hyperframes",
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
                ROOT / "tests/riferimento/hyperframes",
            ),
        )
        self.assertEqual(paths.STATES, ("bozze", "approvati", "pubblicati"))


class CommandProject(ProjectTest):
    """`reelforge` run from a subfolder of a temporary project: the helpers, without tests."""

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


class CommandTest(CommandProject):
    """`reelforge` run from a subfolder of a temporary project."""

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


class BrandPackModulesTest(CommandProject):
    """The modules the brand pack names, in a folder of the project listed in python_path: the
    engine imports them without being installed with them."""

    def setUp(self) -> None:
        super().setUp()
        write_fake_modules(self.root / "social")
        self.add_post(self.root / "posts" / "to-review" / "trial")

    def write_config(self, text: str = VALID) -> None:
        super().write_config(text)
        name_fake_modules(self.root / "pack")

    def test_with_python_path_the_modules_load_and_the_checks_run(self) -> None:
        self.write_config('python_path = ["social"]\n\n' + VALID)
        done = self.build("check", "trial")
        self.assertEqual(done.returncode, 0, done.stderr)
        copy = self.root / "posts" / "to-review" / "trial" / "copy.json"
        text = json.loads(copy.read_text())
        copy.write_text(json.dumps(text | {"caption": "Un post vietato."}, ensure_ascii=False))
        done = self.build("check", "trial")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("fakepack.rules: no «vietato»", done.stderr)

    def test_without_python_path_the_module_cannot_be_imported(self) -> None:
        self.write_config()
        done = self.build("check", "trial")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn(
            "cover.art is «fakepack.cover», a module that cannot be imported", done.stderr
        )
        self.assertNotIn("Traceback", done.stderr)

    def test_a_module_still_missing_names_the_python_path_folders_first(self) -> None:
        (self.root / "lib").mkdir()
        self.write_config('python_path = ["social", "lib"]\n\n' + VALID)
        (self.root / "social" / "fakepack" / "cover.py").unlink()
        done = self.build("check", "trial")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn(
            "cover.art is «fakepack.cover», a module that cannot be imported (No module named "
            f"'fakepack.cover'); folders searched: {self.root / 'social'}, {self.root / 'lib'}, ",
            done.stderr,
        )
        self.assertIn("a folder listed in python_path of reelforge.toml", done.stderr)
        self.assertNotIn("Traceback", done.stderr)


POST_TYPES = """
[post_types.story]
model = "startup"
facts_command = ["python3", "source.py", "--json"]

[post_types.topic]
model = "explainer"
facts_command = "python3 other.py"

[post_types.free]
model = "explainer"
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

    def test_the_old_italian_name_of_the_explainer_model_says_its_new_name(self) -> None:
        old = POST_TYPES.replace(
            '[post_types.topic]\nmodel = "explainer"', '[post_types.topic]\nmodel = "spiegazione"'
        )
        self.write_config(VALID + old)
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        message = str(error.exception)
        self.assertIn("post_types.topic.model", message)
        self.assertIn("«spiegazione» is now «explainer»", message)

    def test_the_test_project_declares_the_explainer_without_source(self) -> None:
        types = load(ROOT).post_types
        self.assertEqual(set(types), {"explainer"})
        self.assertEqual(types["explainer"].model, "explainer")
        self.assertIsNone(types["explainer"].facts_command)


# The Providers a project gets when it chooses none.
DEFAULT_PROVIDERS = {
    "speech": "elevenlabs",
    "transcription": "openai-compatible",
    "images": "codex",
    "renderer": "hyperframes",
}
# The section the openai-compatible Image Provider needs, once it is chosen.
IMAGE_SECTION = """
[images.openai-compatible]
url = "http://localhost:8080"
model = "gpt-image-1"
key_env = "IMAGES_TEST_KEY"
"""


class JoinedTest(unittest.TestCase):
    """The «a, b and c» of the lines that name several keys."""

    def test_one_two_and_more_items(self) -> None:
        self.assertEqual(joined(["url"]), "url")
        self.assertEqual(joined(["url", "model"]), "url and model")
        self.assertEqual(joined(["url", "model", "key_env"]), "url, model and key_env")


class ProvidersTest(ProjectTest):
    """The Providers: one per kind of work, from the optional [providers] table."""

    def test_without_the_table_or_a_kind_each_kind_takes_its_default(self) -> None:
        self.write_config()
        self.assertEqual(load(self.inside).providers, DEFAULT_PROVIDERS)
        self.write_config(VALID + '\n[providers]\nimages = "openai-compatible"\n' + IMAGE_SECTION)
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
            + IMAGE_SECTION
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

    def test_one_image_provider_name_is_a_list_of_one(self) -> None:
        self.write_config()
        self.assertEqual(load(self.inside).image_providers, ("codex",))
        self.write_config(VALID + '\n[providers]\nimages = "agy"\n')
        project = load(self.inside)
        self.assertEqual(project.providers["images"], "agy")
        self.assertEqual(project.image_providers, ("agy",))

    def test_images_takes_a_list_in_order_of_preference_the_first_the_default(self) -> None:
        self.write_config(VALID + '\n[providers]\nimages = ["agy", "codex"]\n')
        project = load(self.inside)
        self.assertEqual(project.providers, {**DEFAULT_PROVIDERS, "images": "agy"})
        self.assertEqual(project.image_providers, ("agy", "codex"))

    def test_a_list_of_image_providers_takes_the_settings_of_each(self) -> None:
        self.write_config(
            VALID + '\n[providers]\nimages = ["agy", "openai-compatible"]\n' + IMAGE_SECTION
        )
        project = load(self.inside)
        self.assertIsNone(project.image_settings)
        self.assertEqual(project.image_settings_of["openai-compatible"].model, "gpt-image-1")
        self.write_config(VALID + '\n[providers]\nimages = ["agy", "openai-compatible"]\n')
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertIn("images.openai-compatible is missing", str(error.exception))

    def test_a_wrong_list_of_image_providers_is_refused_in_one_line(self) -> None:
        for written in ("[]", '["agy", "agy"]', '["agy", 3]'):
            with self.subTest(value=written):
                self.write_config(VALID + f"\n[providers]\nimages = {written}\n")
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertEqual(
                    str(error.exception),
                    f"{self.root / 'reelforge.toml'}: providers.images is one name or a list of "
                    "names without repeats, in order of preference, among codex, "
                    "openai-compatible, agy",
                )
        self.write_config(VALID + '\n[providers]\nimages = ["agy", "google"]\n')
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertEqual(
            str(error.exception),
            f"{self.root / 'reelforge.toml'}: providers.images is «google», but the engine knows "
            "only codex, openai-compatible, agy",
        )

    def test_only_images_takes_a_list(self) -> None:
        self.write_config(VALID + '\n[providers]\nspeech = ["elevenlabs"]\n')
        with self.assertRaises(ConfigError):
            load(self.inside)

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


# The openai-compatible Image Provider chosen, with its settings, as a project writes them.
IMAGE_SETTINGS = '\n[providers]\nimages = "openai-compatible"\n' + IMAGE_SECTION


class ImageSettingsTest(ProjectTest):
    """The settings of the Image Provider, [images.<provider>]: required only when the project
    chooses openai-compatible, the one provider that has settings."""

    def test_the_chosen_provider_takes_its_settings_from_its_section(self) -> None:
        self.write_config(VALID + IMAGE_SETTINGS + 'size = "1024x1536"\n')
        settings = load(self.inside).image_settings
        self.assertEqual(
            (settings.url, settings.model, settings.key_env, settings.size),
            ("http://localhost:8080", "gpt-image-1", "IMAGES_TEST_KEY", "1024x1536"),
        )
        # The size is optional: without it the server picks.
        self.write_config(VALID + IMAGE_SETTINGS)
        self.assertIsNone(load(self.inside).image_settings.size)

    def test_codex_needs_no_section(self) -> None:
        self.write_config()
        self.assertIsNone(load(self.inside).image_settings)

    def test_a_missing_section_is_refused_in_one_line(self) -> None:
        self.write_config(VALID + '\n[providers]\nimages = "openai-compatible"\n')
        with self.assertRaises(ConfigError) as error:
            load(self.inside)
        self.assertEqual(
            str(error.exception),
            f"{self.root / 'reelforge.toml'}: images.openai-compatible is missing (the settings "
            "of the Image Provider chosen in providers.images), a table with url, model and "
            "key_env",
        )

    def test_a_missing_field_is_refused_in_one_line(self) -> None:
        meanings = {
            "url": "the address of the server, without /v1",
            "model": "the image model of the server",
            "key_env": "the name of the variable with the key",
        }
        lines = IMAGE_SETTINGS.splitlines(keepends=True)
        for key, meaning in meanings.items():
            with self.subTest(key=key):
                self.write_config(VALID + "".join(x for x in lines if not x.startswith(key)))
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertEqual(
                    str(error.exception),
                    f"{self.root / 'reelforge.toml'}: images.openai-compatible.{key} is missing "
                    f"({meaning}), a non-empty string",
                )


class ImageSettingsInfoTest(CommandTest):
    """`reelforge info` shows the settings of the Image Provider, never its key."""

    def info(self, *argv: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "reelforge", "info", *argv],
            cwd=self.inside,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
            env={**os.environ, "IMAGES_TEST_KEY": "sk-secret-value"},
        )

    def test_info_shows_the_settings_and_never_the_key(self) -> None:
        self.write_config(VALID + IMAGE_SETTINGS)
        (self.root / ".env").write_text("IMAGES_TEST_KEY=sk-secret-in-file\n")
        done = self.info("--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            json.loads(done.stdout)["provider_settings"],
            {
                "images": {
                    "url": "http://localhost:8080",
                    "model": "gpt-image-1",
                    "key_env": "IMAGES_TEST_KEY",
                    "size": None,
                }
            },
        )
        people = self.info()
        self.assertEqual(people.returncode, 0, people.stderr)
        self.assertIn(
            "provider images settings: url http://localhost:8080, model gpt-image-1, key in "
            "IMAGES_TEST_KEY",
            people.stdout,
        )
        for output in (done.stdout + done.stderr, people.stdout + people.stderr):
            self.assertNotIn("sk-secret", output)

    def test_codex_has_no_settings(self) -> None:
        self.write_config()
        done = self.info("--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["provider_settings"], {})

    def test_info_shows_the_settings_of_every_declared_image_provider(self) -> None:
        self.write_config(
            VALID + '\n[providers]\nimages = ["agy", "openai-compatible"]\n' + IMAGE_SECTION
        )
        done = self.info("--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        # The default (agy) has none: the settings of another declared one are under its section.
        self.assertEqual(
            json.loads(done.stdout)["provider_settings"],
            {
                "images.openai-compatible": {
                    "url": "http://localhost:8080",
                    "model": "gpt-image-1",
                    "key_env": "IMAGES_TEST_KEY",
                    "size": None,
                }
            },
        )
        self.assertIn(
            "provider images.openai-compatible settings: url http://localhost:8080, model "
            "gpt-image-1, key in IMAGES_TEST_KEY",
            self.info().stdout,
        )
        # The default with settings keeps them under images, as with one name.
        self.write_config(
            VALID + '\n[providers]\nimages = ["openai-compatible", "agy"]\n' + IMAGE_SECTION
        )
        done = self.info("--json")
        self.assertEqual(list(json.loads(done.stdout)["provider_settings"]), ["images"])

    def test_info_shows_the_list_of_image_providers(self) -> None:
        self.write_config()
        one = self.info("--json")
        self.assertEqual(one.returncode, 0, one.stderr)
        self.assertEqual(json.loads(one.stdout)["providers"]["images"], "codex")
        self.assertEqual(json.loads(one.stdout)["image_providers"], ["codex"])
        self.assertNotIn("image providers:", self.info().stdout)
        self.write_config(VALID + '\n[providers]\nimages = ["agy", "codex"]\n')
        several = self.info("--json")
        self.assertEqual(several.returncode, 0, several.stderr)
        self.assertEqual(json.loads(several.stdout)["providers"]["images"], "agy")
        self.assertEqual(json.loads(several.stdout)["image_providers"], ["agy", "codex"])
        people = self.info()
        self.assertIn("provider images: agy\n", people.stdout)
        self.assertIn("image providers: agy, codex\n", people.stdout)


class ChecksConfigTest(ProjectTest):
    """Project-declared check commands: the optional [checks] table in reelforge.toml."""

    def test_without_checks_or_with_empty_checks_none_are_declared(self) -> None:
        self.write_config()
        self.assertEqual(load(self.inside).checks, ())
        for section in ("[checks]\n", "[checks]\ncommands = []\n"):
            with self.subTest(section=section):
                self.write_config(VALID + "\n" + section)
                self.assertEqual(load(self.inside).checks, ())

    def test_declared_commands_keep_their_order(self) -> None:
        self.write_config(
            VALID
            + '\n[checks]\ncommands = [["python3", "check.py"], '
            + '["python3", "other.py", "--strict"]]\n'
        )
        self.assertEqual(
            load(self.inside).checks,
            (("python3", "check.py"), ("python3", "other.py", "--strict")),
        )

    def test_after_render_commands_are_read_apart_from_the_commands(self) -> None:
        self.write_config(
            VALID
            + '\n[checks]\ncommands = [["python3", "check.py"]]\n'
            + 'after_render = [["python3", "-B", "layout.py"]]\n'
        )
        loaded = load(self.inside)
        self.assertEqual(loaded.checks, (("python3", "check.py"),))
        self.assertEqual(loaded.after_render_checks, (("python3", "-B", "layout.py"),))
        self.write_config(VALID + '\n[checks]\ncommands = [["python3", "check.py"]]\n')
        self.assertEqual(load(self.inside).after_render_checks, ())

    def test_malformed_after_render_checks_are_refused_with_the_key(self) -> None:
        for toml, key in (
            ('after_render = "python3 layout.py"', "checks.after_render"),
            ('after_render = ["python3", "layout.py"]', "checks.after_render[0]"),
            ('after_render = [["python3", ""]]', "checks.after_render[0]"),
        ):
            with self.subTest(toml=toml):
                self.write_config(VALID + f"\n[checks]\n{toml}\n")
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn(key, str(error.exception))

    def test_malformed_checks_are_refused_with_the_key(self) -> None:
        wrong = {
            "checks": 'checks = [["python3", "check.py"]]\n\n' + VALID,
            "checks.command": VALID + '\n[checks]\ncommand = [["python3", "check.py"]]\n',
            "checks.commands": VALID + '\n[checks]\ncommands = "python3 check.py"\n',
            "checks.commands[0]": VALID + '\n[checks]\ncommands = ["python3", "check.py"]\n',
        }
        for key, toml in wrong.items():
            with self.subTest(key=key):
                self.write_config(toml)
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn(key, str(error.exception))
        bad_commands = (
            "[[]]",
            '[["python3", ""]]',
            '[["python3", "   "]]',
            '[["python3", 3]]',
        )
        for bad_command in bad_commands:
            with self.subTest(commands=bad_command):
                self.write_config(VALID + f"\n[checks]\ncommands = {bad_command}\n")
                with self.assertRaises(ConfigError) as error:
                    load(self.inside)
                self.assertIn("checks.commands[0]", str(error.exception))
