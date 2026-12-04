"""One registry per kind of Provider: the Image Providers (images.ADAPTERS) and the Renderers
(renderer.ADAPTERS). Each adapter declares its name and the dataclass of its settings, and
reelforge.toml loading, `reelforge init` and `reelforge provider set` accept the names and
require the settings through it: an adapter added to the registry is accepted by all three, and
the names, the accepted values and the messages of before stay the same."""

import contextlib
import dataclasses
import json
import tempfile
import tomllib
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar
from unittest import mock

from reelforge import config, images, registry, renderer
from reelforge.config import PROVIDERS, ConfigError, load
from reelforge.hyperframes import HyperFrames

from .examples import run_cli

ROOT = Path(__file__).resolve().parent.parent

PROJECT = """\
[folders]
content = "c"
renders = "r"
examples = "e"
brand = "b"

[states]
drafts = "d"
approved = "a"
published = "p"

[page]
type = "educational"
language = "en"
formats = ["reel"]
"""


@dataclasses.dataclass(frozen=True)
class StudioSettings:
    """The settings of the test Image Provider `studio`: one required, one optional."""

    host: str = dataclasses.field(metadata={"what": "the host of the studio"})
    style: str | None = dataclasses.field(default=None, metadata={"what": "the house style"})


class Sketchpad(images.Adapter):
    """A test Image Provider without settings."""

    name = "sketchpad"

    def draw(self, prompt: str, references: Sequence[Path], name: str) -> bytes:
        return b"\x89PNG sketchpad"


@dataclasses.dataclass
class Studio(images.Adapter):
    """A test Image Provider with settings, [images.studio]."""

    name: ClassVar[str] = "studio"
    schema: ClassVar[type] = StudioSettings
    settings: StudioSettings
    root: Path

    def draw(self, prompt: str, references: Sequence[Path], name: str) -> bytes:
        return b"\x89PNG studio"


class Plotter(HyperFrames):
    """A test Renderer."""

    name = "plotter"


class RegistryTest(unittest.TestCase):
    """A temporary project; reelforge.toml loading, init and provider set run in-process."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "reelforge.toml"

    def load(self, providers: str) -> config.Config:
        self.file.write_text(PROJECT + providers)
        return load(self.root)

    def load_problem(self, providers: str) -> str:
        with self.assertRaises(ConfigError) as stop:
            self.load(providers)
        return str(stop.exception).removeprefix(f"{self.file}: ")

    def set_provider(self, kind: str, name: str, extra: str = "") -> tuple[str, object]:
        """What `reelforge provider set <kind> <name>` prints and its exit code."""
        self.file.write_text(PROJECT + extra)
        with contextlib.chdir(self.root):
            return run_cli("provider", "set", kind, name)

    def init(self, answers: dict, *flags: str) -> tuple[str, object]:
        """What `reelforge init` prints and its exit code, in the empty project folder."""
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        file = folder / "answers.json"
        file.write_text(json.dumps({"language": "en", "name": "X", **answers}))
        with contextlib.chdir(self.root):
            return run_cli("init", "--answers", str(file), *flags)

    def written(self) -> dict:
        return tomllib.loads(self.file.read_text())


class EveryNameHasAnAdapterTest(RegistryTest):
    def test_the_names_the_config_accepts_are_the_names_of_the_adapters(self) -> None:
        for kind, adapters in (("images", images.ADAPTERS), ("renderer", renderer.ADAPTERS)):
            with self.subTest(kind=kind):
                self.assertEqual(PROVIDERS[kind], tuple(adapters))
                for name, adapter in adapters.items():
                    self.assertEqual(adapter.name, name)

    def test_the_names_and_their_order_are_those_of_before(self) -> None:
        self.assertEqual(
            dict(PROVIDERS),
            {
                "speech": ("elevenlabs", "openai-compatible"),
                "transcription": ("openai-compatible",),
                "images": ("codex", "openai-compatible", "agy"),
                "renderer": ("hyperframes",),
            },
        )

    def test_the_settings_the_config_requires_are_those_the_adapter_declares(self) -> None:
        self.assertIs(images.ADAPTERS["openai-compatible"].schema, config.ImageSettings)
        for name in ("codex", "agy"):
            self.assertIsNone(images.ADAPTERS[name].schema)
        self.assertIsNone(renderer.ADAPTERS["hyperframes"].schema)
        problem = self.load_problem('[providers]\nimages = "openai-compatible"\n')
        self.assertEqual(
            problem,
            "images.openai-compatible is missing (the settings of the Image Provider chosen in "
            "providers.images), a table with url, model and key_env",
        )

    def test_the_project_of_the_repo_loads_with_its_providers_of_before(self) -> None:
        project = load(ROOT)
        self.assertEqual(
            project.providers,
            {
                "speech": "elevenlabs",
                "transcription": "openai-compatible",
                "images": "codex",
                "renderer": "hyperframes",
            },
        )
        self.assertEqual((project.image_providers, project.image_settings_of), (("codex",), {}))


class NewImageProviderTest(RegistryTest):
    """An Image Provider added to the registry: accepted everywhere, its settings required."""

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(
            mock.patch.dict(images.ADAPTERS, {"sketchpad": Sketchpad, "studio": Studio})
        )

    def test_reelforge_toml_accepts_it_alone_and_in_a_list(self) -> None:
        self.assertEqual(
            self.load('[providers]\nimages = "sketchpad"\n').image_providers, ("sketchpad",)
        )
        project = self.load(
            '[providers]\nimages = ["studio", "codex"]\n[images.studio]\nhost = "h"\n'
        )
        self.assertEqual(project.image_providers, ("studio", "codex"))
        self.assertEqual(project.image_settings_of, {"studio": StudioSettings(host="h")})

    def test_reelforge_toml_requires_its_declared_settings(self) -> None:
        self.assertEqual(
            self.load_problem('[providers]\nimages = "studio"\n'),
            "images.studio is missing (the settings of the Image Provider chosen in "
            "providers.images), a table with host",
        )
        self.assertEqual(
            self.load_problem('[providers]\nimages = "studio"\n[images.studio]\nhost = ""\n'),
            "images.studio.host is missing (the host of the studio), a non-empty string",
        )

    def test_an_unknown_name_lists_it_among_the_known_ones(self) -> None:
        self.assertEqual(
            self.load_problem('[providers]\nimages = "nope"\n'),
            "providers.images is «nope», but the engine knows only codex, openai-compatible, agy, "
            "sketchpad, studio",
        )

    def test_provider_set_accepts_it_and_asks_for_its_settings(self) -> None:
        self.assertEqual(
            self.set_provider("images", "sketchpad"),
            (f"{self.file}: providers.images is now «sketchpad»\n", 0),
        )
        self.assertEqual(self.written()["providers"], {"images": "sketchpad"})
        self.assertEqual(
            self.set_provider("images", "studio"),
            (
                "",
                f"{self.file}: providers.images «studio» needs its settings in [images.studio]: "
                "add the table with host (the host of the studio), then run again; nothing "
                "changed",
            ),
        )

    def test_init_accepts_it_and_writes_its_settings(self) -> None:
        printed, code = self.init(
            {"providers": {"images": "studio"}, "images_settings": {"host": "h"}}
        )
        self.assertEqual(code, 0, printed)
        self.assertEqual(self.written()["images"], {"studio": {"host": "h"}})
        self.assertEqual(load(self.root).image_settings_of, {"studio": StudioSettings(host="h")})

    def test_init_requires_its_settings(self) -> None:
        self.assertEqual(
            self.init({"providers": {"images": "studio"}}),
            (
                "",
                "reelforge init: images is studio, whose settings (images_settings, or the "
                "--images-<setting> flags) lack host (the host of the studio)",
            ),
        )
        self.assertEqual(
            self.init({"providers": {"images": "sketchpad"}, "images_settings": {"host": "h"}}),
            (
                "",
                "reelforge init: images_settings are the settings of openai-compatible, studio, "
                "but images is sketchpad, which has none",
            ),
        )


class NewRendererTest(RegistryTest):
    """A Renderer added to the registry: accepted by the three, and the one the project gets."""

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch.dict(renderer.ADAPTERS, {"plotter": Plotter}))

    def test_reelforge_toml_accepts_it(self) -> None:
        self.assertEqual(
            self.load('[providers]\nrenderer = "plotter"\n').providers["renderer"], "plotter"
        )

    def test_provider_set_accepts_it(self) -> None:
        self.assertEqual(
            self.set_provider("renderer", "plotter"),
            (f"{self.file}: providers.renderer is now «plotter»\n", 0),
        )

    def test_init_accepts_it(self) -> None:
        printed, code = self.init({}, "--renderer", "plotter")
        self.assertEqual(code, 0, printed)
        self.assertEqual(self.written()["providers"]["renderer"], "plotter")


class NewVoiceProviderTest(RegistryTest):
    """A Speech or Transcription Provider added to the voice sections the Engine declares for the
    adapters of the voice skill: accepted by reelforge.toml loading, init and provider set."""

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(
            mock.patch.dict(config.VOICE_SECTIONS, {"piper": {"model": "the voice model"}})
        )
        self.enterContext(mock.patch.dict(registry.TRANSCRIPTION_SECTIONS, {"whisper": {}}))

    def test_reelforge_toml_accepts_them(self) -> None:
        project = self.load('[providers]\nspeech = "piper"\ntranscription = "whisper"\n')
        self.assertEqual(
            (project.providers["speech"], project.providers["transcription"]),
            ("piper", "whisper"),
        )
        self.assertEqual(
            self.load_problem('[providers]\nspeech = "nope"\n'),
            "providers.speech is «nope», but the engine knows only elevenlabs, "
            "openai-compatible, piper",
        )

    def test_provider_set_accepts_them(self) -> None:
        self.assertEqual(
            self.set_provider("speech", "piper"),
            (
                f"{self.file}: providers.speech is now «piper»\nthe brand pack voice file, the "
                "speech_voice key of [knowledge] in brand.toml, needs the section [piper] with "
                "model (the voice model)\n",
                0,
            ),
        )
        self.assertEqual(
            self.set_provider("transcription", "whisper"),
            (f"{self.file}: providers.transcription is now «whisper»\n", 0),
        )

    def test_init_accepts_them(self) -> None:
        printed, code = self.init({}, "--speech", "piper", "--transcription", "whisper")
        self.assertEqual(code, 0, printed)
        providers = self.written()["providers"]
        self.assertEqual((providers["speech"], providers["transcription"]), ("piper", "whisper"))


class SpeechAndTranscriptionOfBeforeTest(RegistryTest):
    """The Speech and Transcription Providers reelforge.toml loading, init and provider set
    accept and refuse, with the lines of before."""

    def test_reelforge_toml(self) -> None:
        project = self.load('[providers]\nspeech = "openai-compatible"\n')
        self.assertEqual(project.providers["speech"], "openai-compatible")
        project = self.load('[providers]\ntranscription = "openai-compatible"\n')
        self.assertEqual(project.providers["transcription"], "openai-compatible")
        cases = {
            '[providers]\ntranscription = "elevenlabs"\n': "providers.transcription is "
            "«elevenlabs», but the engine knows only openai-compatible",
            '[providers]\nspeech = ["elevenlabs"]\n': "providers.speech is «['elevenlabs']», "
            "but the engine knows only elevenlabs, openai-compatible",
            '[providers]\nspeech = ""\n': "providers.speech is «», but the engine knows only "
            "elevenlabs, openai-compatible",
        }
        for providers, problem in cases.items():
            with self.subTest(providers=providers):
                self.assertEqual(self.load_problem(providers), problem)

    def test_provider_set(self) -> None:
        self.assertEqual(
            self.set_provider("speech", "openai-compatible"),
            (
                f"{self.file}: providers.speech is now «openai-compatible»\n"
                "the brand pack voice file, the speech_voice key of [knowledge] in brand.toml, "
                "needs the section [openai-compatible] with url (the address of the server, "
                "without /v1), voice (the name of the voice on the server) and model (the Speech "
                "Model of the server)\n",
                0,
            ),
        )
        self.assertEqual(
            self.set_provider("transcription", "openai-compatible"),
            (f"{self.file}: providers.transcription is now «openai-compatible»\n", 0),
        )
        cases = {
            ("speech", "codex"): "providers.speech is «codex», but the engine knows only "
            "elevenlabs, openai-compatible",
            ("transcription", "elevenlabs"): "providers.transcription is «elevenlabs», but the "
            "engine knows only openai-compatible",
        }
        for (kind, name), problem in cases.items():
            with self.subTest(kind=kind, name=name):
                self.assertEqual(self.set_provider(kind, name), ("", f"{self.file}: {problem}"))
                self.assertEqual(self.file.read_text(), PROJECT)

    def test_init(self) -> None:
        printed, code = self.init(
            {"providers": {"speech": "openai-compatible"}}, "--transcription", "openai-compatible"
        )
        self.assertEqual(code, 0, printed)
        self.assertEqual(
            self.written()["providers"],
            {
                "speech": "openai-compatible",
                "transcription": "openai-compatible",
                "images": "codex",
                "renderer": "hyperframes",
            },
        )
        cases = {
            "unknown speech provider": (
                ({}, "--speech", "codex"),
                "providers.speech is «codex», but the engine knows only elevenlabs, "
                "openai-compatible",
            ),
            "unknown transcription provider": (
                ({"providers": {"transcription": "elevenlabs"}},),
                "providers.transcription is «elevenlabs», but the engine knows only "
                "openai-compatible",
            ),
        }
        for case, ((answers, *flags), problem) in cases.items():
            with self.subTest(case=case):
                self.file.unlink(missing_ok=True)
                self.assertEqual(self.init(answers, *flags), ("", f"reelforge init: {problem}"))
                self.assertFalse(self.file.exists())


class MessagesOfBeforeTest(RegistryTest):
    """The values reelforge.toml loading, init and provider set refuse, with the lines of
    before (the registry changes where they are checked, not what they say)."""

    def test_reelforge_toml(self) -> None:
        cases = {
            '[providers]\nmusic = "x"\n': "providers.music is not a kind of Provider: the kinds "
            "are speech, transcription, images, renderer",
            '[providers]\nrenderer = "nope"\n': "providers.renderer is «nope», but the engine "
            "knows only hyperframes",
            '[providers]\nimages = "nope"\n': "providers.images is «nope», but the engine knows "
            "only codex, openai-compatible, agy",
            '[providers]\nspeech = "codex"\n': "providers.speech is «codex», but the engine "
            "knows only elevenlabs, openai-compatible",
            "[providers]\nimages = []\n": "providers.images is one name or a list of names "
            "without repeats, in order of preference, among codex, openai-compatible, agy",
            '[providers]\nimages = ["codex", "codex"]\n': "providers.images is one name or a "
            "list of names without repeats, in order of preference, among codex, "
            "openai-compatible, agy",
            '[providers]\nrenderer = ["hyperframes"]\n': "providers.renderer is "
            "«['hyperframes']», but the engine knows only hyperframes",
            '[providers]\nimages = "openai-compatible"\n[images.openai-compatible]\nurl = ""\n': (
                "images.openai-compatible.url is missing (the address of the server, without "
                "/v1), a non-empty string"
            ),
            '[providers]\nimages = "openai-compatible"\n[images.openai-compatible]\nurl = "u"\n'
            'model = "m"\nkey_env = "k"\nsize = ""\n': "images.openai-compatible.size (the size "
            "of the images, like 1024x1024), if present, is a non-empty string",
        }
        for providers, problem in cases.items():
            with self.subTest(providers=providers):
                self.assertEqual(self.load_problem(providers), problem)
        self.file.write_text("providers = 3\n" + PROJECT)
        with self.assertRaises(ConfigError) as stop:
            load(self.root)
        self.assertEqual(
            str(stop.exception),
            f"{self.file}: providers is a table of Providers by kind: the kinds are speech, "
            "transcription, images, renderer",
        )

    def test_provider_set(self) -> None:
        cases = {
            ("music", "x"): "providers.music is not a kind of Provider: the kinds are speech, "
            "transcription, images, renderer",
            ("renderer", "nope"): "providers.renderer is «nope», but the engine knows only "
            "hyperframes",
            ("images", "elevenlabs"): "providers.images is «elevenlabs», but the engine knows "
            "only codex, openai-compatible, agy",
            ("images", "openai-compatible"): "providers.images «openai-compatible» needs its "
            "settings in [images.openai-compatible]: add the table with url (the address of the "
            "server, without /v1), model (the image model of the server) and key_env (the name "
            "of the variable with the key), then run again; nothing changed",
        }
        for (kind, name), problem in cases.items():
            with self.subTest(kind=kind, name=name):
                self.assertEqual(self.set_provider(kind, name), ("", f"{self.file}: {problem}"))
                self.assertEqual(self.file.read_text(), PROJECT)

    def test_init(self) -> None:
        cases = {
            "unknown renderer": (
                ({}, "--renderer", "nope"),
                "providers.renderer is «nope», but the engine knows only hyperframes",
            ),
            "unknown image provider": (
                ({"providers": {"images": "nope"}},),
                "providers.images is «nope», but the engine knows only codex, "
                "openai-compatible, agy",
            ),
            "a list of image providers": (
                ({"providers": {"images": ["codex", "agy"]}},),
                "providers.images takes one Image Provider here: add the others later to "
                "providers.images of reelforge.toml, in order of preference",
            ),
            "settings for a provider without": (
                ({}, "--images-url", "u"),
                "images_settings are the settings of openai-compatible, but images is codex, "
                "which has none",
            ),
            "settings missing": (
                ({}, "--images", "openai-compatible"),
                "images is openai-compatible, whose settings (images_settings, or the "
                "--images-<setting> flags) lack url (the address of the server, without /v1), "
                "model (the image model of the server) and key_env (the name of the variable "
                "with the key)",
            ),
            "unknown setting": (
                ({"providers": {"images": "openai-compatible"}, "images_settings": {"x": "u"}},),
                "images_settings is a table with url, model, key_env, size",
            ),
            "empty setting": (
                (
                    {
                        "providers": {"images": "openai-compatible"},
                        "images_settings": {"url": "u", "model": "m", "key_env": "k", "size": ""},
                    },
                ),
                "images_settings.size (the size of the images, like 1024x1024) is a non-empty "
                "string",
            ),
        }
        for case, ((answers, *flags), problem) in cases.items():
            with self.subTest(case=case):
                self.assertEqual(self.init(answers, *flags), ("", f"reelforge init: {problem}"))
                self.assertFalse(self.file.exists())


if __name__ == "__main__":
    unittest.main()
