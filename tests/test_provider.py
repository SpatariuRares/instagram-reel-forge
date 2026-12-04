"""`reelforge provider`: the Provider of each kind of work of a project, and `reelforge provider
set <kind> <name>` to change it in reelforge.toml without editing it by hand. The command changes
only the line of that kind (or adds the table or the kind), so the rest of the file stays
byte-identical; on any stop the file is unchanged."""

import contextlib
import dataclasses
import importlib
import sys
import tempfile
import unittest
from pathlib import Path

from reelforge import cli, config, provider, registry
from reelforge.config import PROVIDERS, load

from .examples import run_cli

ROOT = Path(__file__).resolve().parent.parent

# A project as a person writes it, with comments that must survive a change.
PROJECT = """\
# My page: the configuration of the engine.
[folders]
content = "posts"      # the texts
renders = "built"
examples = "trials"
brand = "pack"

[states]
drafts = "to-review"
approved = "ready"
published = "out"

[page]
type = "educational"
language = "en"
formats = ["reel", "carousel"]
"""
TABLE = """
# Who does the work.
[providers]
speech = "elevenlabs"   # the presenter's voice
images = "codex"

# Kept for later.
[post_types.explainer]
model = "explainer"
"""
IMAGE_SECTION = """
[images.openai-compatible]
url = "http://localhost:8080"
model = "gpt-image-1"
key_env = "IMAGES_TEST_KEY"
"""


class ProviderTest(unittest.TestCase):
    """`reelforge provider` run from a subfolder of a temporary project."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "reelforge.toml"
        self.inside = self.root / "a"
        self.inside.mkdir()

    def write(self, text: str) -> bytes:
        self.file.write_bytes(text.encode())
        return self.file.read_bytes()

    def run_provider(self, *argv: str) -> tuple[str, object]:
        """What the command prints and its exit code, run from inside the project."""
        with contextlib.chdir(self.inside):
            return run_cli("provider", *argv)

    def provider(self, *argv: str) -> str:
        """What the command prints; a stop fails the test."""
        printed, code = self.run_provider(*argv)
        self.assertEqual(code, 0)
        return printed

    def stopped(self, *argv: str) -> str:
        """The message the command stops with."""
        _, code = self.run_provider(*argv)
        self.assertNotIn(code, (0, None))
        return str(code)


class ListTest(ProviderTest):
    def test_every_kind_with_its_current_provider_and_the_known_ones(self) -> None:
        self.write(PROJECT + '\n[providers]\nspeech = "openai-compatible"\n')
        self.assertEqual(
            self.provider(),
            "speech         openai-compatible  (known: elevenlabs, openai-compatible)\n"
            "transcription  openai-compatible  (known: openai-compatible)\n"
            "images         codex              (known: codex, openai-compatible, agy)\n"
            "renderer       hyperframes        (known: hyperframes)\n",
        )


class SetTest(ProviderTest):
    def test_only_the_line_of_the_kind_changes(self) -> None:
        before = self.write(PROJECT + TABLE)
        self.provider("set", "speech", "openai-compatible")
        self.assertEqual(
            self.file.read_bytes(),
            before.replace(b'speech = "elevenlabs"', b'speech = "openai-compatible"'),
        )
        self.assertEqual(load(self.inside).providers["speech"], "openai-compatible")

    def test_a_file_with_windows_line_ends_keeps_them(self) -> None:
        for project, added in (
            (PROJECT + TABLE, b""),
            (PROJECT, b'\r\n[providers]\r\nspeech = "openai-compatible"\r\n'),
        ):
            with self.subTest(table="[providers]" in project):
                before = self.write(project.replace("\n", "\r\n"))
                self.provider("set", "speech", "openai-compatible")
                self.assertEqual(
                    self.file.read_bytes(),
                    before.replace(b'speech = "elevenlabs"', b'speech = "openai-compatible"')
                    + added,
                )
        # A table without the kind, its last line or its header the line before the new one.
        for table in ('[providers]\nimages = "codex"\n', "[providers]\n"):
            with self.subTest(table=table):
                before = self.write((PROJECT + table).replace("\n", "\r\n"))
                self.provider("set", "speech", "openai-compatible")
                self.assertEqual(
                    self.file.read_bytes(), before + b'speech = "openai-compatible"\r\n'
                )

    def test_without_the_table_it_is_added_at_the_end(self) -> None:
        for project in (PROJECT, PROJECT.removesuffix("\n")):
            with self.subTest(final_newline=project.endswith("\n")):
                before = self.write(project)
                self.provider("set", "speech", "openai-compatible")
                self.assertEqual(
                    self.file.read_bytes(),
                    PROJECT.encode() + b'\n[providers]\nspeech = "openai-compatible"\n',
                )
                self.assertTrue(self.file.read_bytes().startswith(before))
                self.assertEqual(load(self.inside).providers["speech"], "openai-compatible")

    def test_without_the_kind_it_is_added_after_the_last_one_of_the_table(self) -> None:
        before = self.write(
            PROJECT + TABLE.replace('speech = "elevenlabs"   # the presenter\'s voice\n', "")
        )
        self.provider("set", "speech", "openai-compatible")
        self.assertEqual(
            self.file.read_bytes(),
            before.replace(
                b'images = "codex"\n', b'images = "codex"\nspeech = "openai-compatible"\n'
            ),
        )
        self.assertEqual(load(self.inside).providers["speech"], "openai-compatible")

    def test_an_unknown_kind_or_name_stops_like_the_configuration_and_writes_nothing(self) -> None:
        before = self.write(PROJECT + TABLE)
        self.assertEqual(
            self.stopped("set", "video", "hyperframes"),
            f"{self.file}: providers.video is not a kind of Provider: the kinds are speech, "
            "transcription, images, renderer",
        )
        self.assertEqual(
            self.stopped("set", "speech", "google"),
            f"{self.file}: providers.speech is «google», but the engine knows only elevenlabs, "
            "openai-compatible",
        )
        self.assertEqual(self.file.read_bytes(), before)

    def test_the_provider_a_kind_already_has_changes_nothing(self) -> None:
        before = self.write(PROJECT + TABLE)
        self.assertEqual(
            self.provider("set", "speech", "elevenlabs"),
            f"{self.file}: providers.speech is already «elevenlabs»: nothing changed\n",
        )
        self.assertEqual(self.file.read_bytes(), before)

    def test_a_missing_kind_set_to_its_default_is_added(self) -> None:
        # Absent from [providers] the kind takes its default; setting it writes the line.
        before = self.write(PROJECT + TABLE)
        self.assertEqual(
            self.provider("set", "renderer", "hyperframes"),
            f"{self.file}: providers.renderer is now «hyperframes»\n",
        )
        self.assertEqual(
            self.file.read_bytes(),
            before.replace(b'images = "codex"\n', b'images = "codex"\nrenderer = "hyperframes"\n'),
        )
        # Without the table, the table is added.
        before = self.write(PROJECT)
        self.provider("set", "speech", "elevenlabs")
        self.assertEqual(self.file.read_bytes(), before + b'\n[providers]\nspeech = "elevenlabs"\n')

    def test_providers_written_inline_or_as_dotted_keys_stop_and_write_nothing(self) -> None:
        for written in ('providers = { images = "codex" }\n', 'providers.images = "codex"\n'):
            with self.subTest(written=written):
                before = self.write(written + PROJECT)
                self.assertEqual(
                    self.stopped("set", "speech", "openai-compatible"),
                    f"{self.file}: providers is not written as a [providers] table: edit it by "
                    "hand, or write it as a [providers] table; nothing changed",
                )
                self.assertEqual(self.file.read_bytes(), before)

    def test_a_change_the_engine_could_not_read_stops_and_writes_nothing(self) -> None:
        # The rest of the file is wrong: the new text would not load either.
        before = self.write(PROJECT.replace('language = "en"', 'language = "xx"') + TABLE)
        stop = self.stopped("set", "speech", "openai-compatible")
        self.assertTrue(stop.startswith(f"{self.file}: page.language is «xx»"), stop)
        self.assertTrue(
            stop.endswith(" (with providers.speech = «openai-compatible»; nothing changed)"), stop
        )
        self.assertEqual(self.file.read_bytes(), before)


class ImageSettingsTest(ProviderTest):
    """The openai-compatible Image Provider needs [images.openai-compatible]: without it no other
    command could load the project, so `set` stops before writing and says what to add."""

    def test_without_the_section_it_stops_with_the_table_and_its_keys(self) -> None:
        before = self.write(PROJECT + TABLE)
        self.assertEqual(
            self.stopped("set", "images", "openai-compatible"),
            f"{self.file}: providers.images «openai-compatible» needs its settings in "
            "[images.openai-compatible]: add the table with url (the address of the server, "
            "without /v1), model (the image model of the server) and key_env (the name of the "
            "variable with the key), then run again; nothing changed",
        )
        self.assertEqual(self.file.read_bytes(), before)

    def test_with_part_of_the_section_it_names_the_keys_to_add(self) -> None:
        before = self.write(PROJECT + TABLE + '\n[images.openai-compatible]\nurl = "http://x"\n')
        self.assertEqual(
            self.stopped("set", "images", "openai-compatible"),
            f"{self.file}: providers.images «openai-compatible» needs its settings in "
            "[images.openai-compatible]: add model (the image model of the server) and key_env "
            "(the name of the variable with the key), then run again; nothing changed",
        )
        self.assertEqual(self.file.read_bytes(), before)

    def test_with_the_section_it_succeeds(self) -> None:
        before = self.write(PROJECT + TABLE + IMAGE_SECTION)
        self.assertEqual(
            self.provider("set", "images", "openai-compatible"),
            f"{self.file}: providers.images is now «openai-compatible»\n",
        )
        self.assertEqual(
            self.file.read_bytes(),
            before.replace(b'images = "codex"', b'images = "openai-compatible"'),
        )
        settings = load(self.inside).image_settings
        self.assertEqual(
            (settings.url, settings.key_env), ("http://localhost:8080", "IMAGES_TEST_KEY")
        )


class SpeechTest(ProviderTest):
    """The settings of the Speech Provider live in the brand pack voice file, one section per
    provider: a change of Speech Provider says which section it needs."""

    def test_a_new_speech_provider_prints_the_section_of_the_voice_file(self) -> None:
        self.write(PROJECT + TABLE)
        self.assertEqual(
            self.provider("set", "speech", "openai-compatible"),
            f"{self.file}: providers.speech is now «openai-compatible»\n"
            "the brand pack voice file, the speech_voice key of [knowledge] in brand.toml, needs "
            "the section [openai-compatible] with url (the address of the server, without /v1), "
            "voice (the name of the voice on the server) and model (the Speech Model of the "
            "server)\n",
        )
        self.assertEqual(
            self.provider("set", "speech", "elevenlabs").splitlines()[1],
            "the brand pack voice file, the speech_voice key of [knowledge] in brand.toml, needs "
            "the section [elevenlabs] with voice_id (the id of the voice at ElevenLabs (My "
            "Voices, or the API))",
        )

    def test_every_speech_provider_has_a_voice_file_section(self) -> None:
        self.assertEqual(set(config.VOICE_SECTIONS), set(PROVIDERS["speech"]))
        for name in PROVIDERS["speech"]:
            with self.subTest(provider=name):
                self.assertIn(f"[{name}]", config.voice_file_section(name))

    def test_the_transcription_sections_are_the_required_settings_of_the_voice_skill(
        self,
    ) -> None:
        sys.path.insert(0, str(ROOT / "skills" / "voice" / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "skills" / "voice" / "scripts"))
        adapters = importlib.import_module("speech_providers").TRANSCRIPTION_ADAPTERS
        self.assertEqual(tuple(adapters), PROVIDERS["transcription"])
        for name, adapter in adapters.items():
            with self.subTest(provider=name):
                self.assertEqual(
                    registry.TRANSCRIPTION_SECTIONS[name],
                    {
                        key.name: key.metadata["what"]
                        for key in dataclasses.fields(adapter)
                        if key.default is dataclasses.MISSING
                    },
                )

    def test_the_sections_are_the_required_settings_of_the_voice_skill(self) -> None:
        sys.path.insert(0, str(ROOT / "skills" / "voice" / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "skills" / "voice" / "scripts"))
        adapters = importlib.import_module("speech_providers").SPEECH_ADAPTERS
        self.assertEqual(tuple(adapters), PROVIDERS["speech"])
        for name, adapter in adapters.items():
            with self.subTest(provider=name):
                self.assertEqual(
                    config.VOICE_SECTIONS[name],
                    {
                        key.name: key.metadata["what"]
                        for key in dataclasses.fields(adapter)
                        if key.default is dataclasses.MISSING
                    },
                )


class ImageProvidersListTest(ProviderTest):
    """providers.images written as a list: `set images <name>` makes `name` the default, first
    of the list, keeping the others in their order; one not in the list is added first."""

    LIST = TABLE.replace('images = "codex"', 'images = ["agy", "codex"]  # by preference')

    def test_the_overview_shows_the_whole_list(self) -> None:
        self.write(PROJECT + self.LIST)
        self.assertIn(
            "images         agy, codex         (known: codex, openai-compatible, agy)\n",
            self.provider(),
        )

    def test_a_declared_provider_moves_first_and_nothing_is_appended(self) -> None:
        before = self.write(PROJECT + self.LIST)
        self.assertEqual(
            self.provider("set", "images", "codex"),
            f"{self.file}: providers.images is now «codex», then agy\n",
        )
        self.assertEqual(
            self.file.read_bytes(),
            before.replace(b'images = ["agy", "codex"]', b'images = ["codex", "agy"]'),
        )
        project = load(self.inside)
        self.assertEqual(
            (project.providers["images"], project.image_providers), ("codex", ("codex", "agy"))
        )

    def test_the_default_already_first_changes_nothing(self) -> None:
        before = self.write(PROJECT + self.LIST)
        self.assertEqual(
            self.provider("set", "images", "agy"),
            f"{self.file}: providers.images is already «agy», then codex: nothing changed\n",
        )
        self.assertEqual(self.file.read_bytes(), before)

    def test_an_undeclared_provider_is_added_first(self) -> None:
        before = self.write(PROJECT + self.LIST + IMAGE_SECTION)
        self.provider("set", "images", "openai-compatible")
        self.assertEqual(
            self.file.read_bytes(),
            before.replace(
                b'images = ["agy", "codex"]', b'images = ["openai-compatible", "agy", "codex"]'
            ),
        )

    def test_a_list_on_several_lines_becomes_one_line(self) -> None:
        before = self.write(
            PROJECT + self.LIST.replace('["agy", "codex"]', '[\n  "agy",\n  "codex",\n]')
        )
        self.provider("set", "images", "codex")
        self.assertEqual(
            self.file.read_bytes(),
            before.replace(b'[\n  "agy",\n  "codex",\n]', b'["codex", "agy"]'),
        )


class HelpTest(ProviderTest):
    def test_help_prints_the_usage_and_exits_0(self) -> None:
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                printed, code = self.run_provider(flag)
                self.assertEqual(code, 0)
                self.assertIn("usage: reelforge provider [set <kind> <name>]", printed)

    def test_the_help_says_set_changes_the_line_or_adds_it(self) -> None:
        for name, text in (("cli", cli.USAGE), ("provider", provider.__doc__)):
            with self.subTest(text=name):
                flat = " ".join(text.split()).replace("# ", "")
                self.assertNotIn("only that line", flat)
                self.assertNotIn("rewrites only the value", flat)
                self.assertIn("changes the line of that kind or adds it", flat)
                self.assertIn("byte-identical", flat)

    def test_the_help_and_the_readme_describe_the_command(self) -> None:
        readme = (ROOT / "README.md").read_text()
        for line in ("provider ", "provider set <kind> <name>"):
            with self.subTest(line=line):
                self.assertIn(f"\n    {line}", cli.USAGE)
                self.assertIn(f"\nreelforge {line}", readme)


if __name__ == "__main__":
    unittest.main()
