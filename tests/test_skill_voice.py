"""The scripts of the `voice` skill (skills/voice/scripts/, #419): the voice comes from the file of
`[knowledge].speech_voice`, where `synthetic` and the AI line are optional; the Speech Provider is
the project's, with its settings in the section of its name; each adapter builds its request; the
Script Guide is the model's, the provider's default or the brand pack's, and its `tags` flag
decides whether the tags reach the model; the Transcription Provider is the project's, with its
settings in `[check.<provider>]`, optional, and its messages name it; the keys come from the
environment or the project's .env files and are never printed; `lines` keeps the first seed that
the Transcription Provider recognises, keeps the paid audio when it does not answer, skips the
blocks already made and writes the whole voice with the names of the settings.

The providers are replaced by fakes (`urllib.request.urlopen` for the adapters): no network, no
credits. The audio steps need ffmpeg and are skipped without it."""

import contextlib
import dataclasses
import email
import email.policy
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import typing
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "voice"
sys.path.insert(0, str(SKILL / "scripts"))
speech_settings = importlib.import_module("speech_settings")
speech_providers = importlib.import_module("speech_providers")
voice = importlib.import_module("voice")

SETTINGS = """
name = "Test Voice"
synthetic = true
ai_disclosure = "The voice is AI-generated."
seeds = [1, 2, 3]

[elevenlabs]
voice_id = "abc123"

[openai-compatible]
url = "http://127.0.0.1:2/"
voice = "nova"
model = "tts-1"
key_env = "OPENAI_TEST_KEY"

[check.openai-compatible]
url = "http://127.0.0.1:1"

[check.same]
"start-up" = "startup"
"""


def project(root: Path, settings: str | None = SETTINGS, speech: str = "elevenlabs") -> dict:
    """The `reelforge info --json` of a project with the voice settings `settings`, made by the
    Speech Provider `speech`."""
    file = root / "brand" / "knowledge" / "speech-voice.toml"
    if settings is not None:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(settings)
    return {
        "root": str(root),
        "page": {"language": "en"},
        "providers": {"speech": speech, "transcription": "openai-compatible"},
        "brand": {"file": str(root / "brand" / "brand.toml")},
        "knowledge": {"speech_voice": {"path": str(file), "exists": file.exists()}},
    }


class Folder(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()


class SettingsTest(Folder):
    def test_the_voice_comes_from_the_knowledge_file_with_defaults(self) -> None:
        found = speech_settings.load(project(self.root))
        self.assertEqual(found.name, "Test Voice")
        self.assertEqual(found.language, "en")
        self.assertEqual(found.provider, "elevenlabs")
        self.assertEqual(
            dataclasses.asdict(found.speech),
            {
                "voice_id": "abc123",
                "model": "eleven_v3",
                "output_format": "mp3_44100_128",
                "key_env": "ELEVENLABS_API_KEY",
            },
        )
        self.assertEqual(found.seeds, (1, 2, 3))
        self.assertEqual(found.check.same, {"start-up": "startup"})
        self.assertEqual(found.names, speech_settings.NAMES)

    def test_the_provider_is_the_one_of_the_project(self) -> None:
        found = speech_settings.load(project(self.root, speech="openai-compatible"))
        self.assertEqual(found.provider, "openai-compatible")
        self.assertEqual(
            dataclasses.asdict(found.speech),
            {
                "url": "http://127.0.0.1:2/",
                "voice": "nova",
                "model": "tts-1",
                "key_env": "OPENAI_TEST_KEY",
            },
        )
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, speech="other"))
        self.assertIn("elevenlabs, openai-compatible", str(stop.exception))

    def test_top_level_settings_say_where_they_go_for_the_project_s_provider(self) -> None:
        name = 'name = "Test Voice"\n'
        old = SETTINGS.replace(name, name + 'voice_id = "abc123"\nmodel = "eleven_v3"\n')
        said = {
            "elevenlabs": "move voice_id, model under [elevenlabs]",
            "openai-compatible": "move model under [openai-compatible]",
        }
        for provider, move in said.items():
            with self.subTest(provider=provider):
                with self.assertRaises(SystemExit) as stop:
                    speech_settings.load(project(self.root, old, provider))
                message = str(stop.exception)
                self.assertEqual(len(message.splitlines()), 1)
                self.assertIn("speech-voice.toml: voice_id, model at the top level", message)
                self.assertIn(move, message)
                if provider == "openai-compatible":
                    self.assertNotIn("[elevenlabs]", message)
                    self.assertIn("voice_id is not a setting of openai-compatible", message)
                else:
                    self.assertNotIn("not a setting", message)

    def test_a_missing_section_or_setting_names_the_file_the_section_and_the_setting(self) -> None:
        eleven = '[elevenlabs]\nvoice_id = "abc123"\n'
        cases = {
            "no section": ("elevenlabs", SETTINGS.replace(eleven, ""), "[elevenlabs] is missing"),
            "no voice_id": (
                "elevenlabs",
                SETTINGS.replace(eleven, '[elevenlabs]\nmodel = "eleven_v3"\n'),
                "[elevenlabs] voice_id is missing",
            ),
            "no url": (
                "openai-compatible",
                SETTINGS.replace('url = "http://127.0.0.1:2/"\n', ""),
                "[openai-compatible] url is missing",
            ),
            "no model": (
                "openai-compatible",
                SETTINGS.replace('model = "tts-1"\n', ""),
                "[openai-compatible] model is missing",
            ),
        }
        for case, (provider, text, said) in cases.items():
            with self.subTest(case=case):
                with self.assertRaises(SystemExit) as stop:
                    speech_settings.load(project(self.root, text, provider))
                message = str(stop.exception)
                self.assertEqual(len(message.splitlines()), 1)
                self.assertIn("speech-voice.toml: " + said, message)

    def test_only_the_section_of_the_provider_is_required(self) -> None:
        text = SETTINGS.split("[openai-compatible]")[0] + "[check]\n"
        self.assertEqual(speech_settings.load(project(self.root, text)).provider, "elevenlabs")

    def test_files_and_language_can_be_set(self) -> None:
        extra = '[files]\nvoice = "voce"\ntimings = "tempi.json"\n'
        found = speech_settings.load(project(self.root, 'language = "it"\n' + SETTINGS + extra))
        self.assertEqual(found.language, "it")
        self.assertEqual(found.names["voice"], "voce")
        self.assertEqual(found.names["line"], "line")

    def test_without_the_key_it_says_what_to_declare(self) -> None:
        info = project(self.root)
        info["knowledge"] = {}
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(info)
        self.assertIn('speech_voice = "<file>"', str(stop.exception))
        self.assertIn("speech-voice.toml", str(stop.exception))

    def test_a_missing_file_is_refused(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, None))
        self.assertIn("does not exist", str(stop.exception))

    def test_a_voice_without_synthetic_or_not_synthetic_loads(self) -> None:
        cases = {
            "without": (SETTINGS.replace("synthetic = true", ""), None),
            "false": (SETTINGS.replace("synthetic = true", "synthetic = false"), False),
        }
        for case, (text, synthetic) in cases.items():
            with self.subTest(case=case):
                found = speech_settings.load(project(self.root, text))
                self.assertEqual(found.synthetic, synthetic)

    def test_a_voice_without_ai_disclosure_loads(self) -> None:
        text = SETTINGS.replace('ai_disclosure = "The voice is AI-generated."', "")
        found = speech_settings.load(project(self.root, text))
        self.assertIsNone(found.ai_disclosure)

    def test_unknown_file_names_are_refused(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, SETTINGS + '[files]\nwhatever = "x"\n'))
        self.assertIn("whatever", str(stop.exception))

    def test_the_template_is_valid_once_its_provider_section_is_filled_in(self) -> None:
        template = speech_settings.TEMPLATE.read_text()
        cases = {
            "elevenlabs": ("[elevenlabs] voice_id", {"<the voice id>": "abc123"}),
            "openai-compatible": (
                "[openai-compatible] url",
                {"<the server address>": "http://127.0.0.1:8880", "<the voice>": "af_heart"},
            ),
        }
        for provider, (placeholder, values) in cases.items():
            with self.subTest(provider=provider):
                with self.assertRaises(SystemExit) as stop:
                    speech_settings.load(project(self.root, template, provider))
                self.assertIn(
                    f"{placeholder} is still the template's placeholder", str(stop.exception)
                )
                filled = template
                for old, new in values.items():
                    filled = filled.replace(old, new)
                found = speech_settings.load(project(self.root, filled, provider))
                self.assertEqual(found.provider, provider)
                self.assertIsNone(found.check.transcription.url)


class GuideTest(Folder):
    """The Script Guide of the Speech Provider and its model: shipped next to the skill, or the
    brand pack's own file."""

    GUIDES = SKILL / "guides"

    def test_the_model_s_own_guide_is_picked(self) -> None:
        found = speech_settings.load(project(self.root))
        self.assertEqual(found.guide.path, self.GUIDES / "elevenlabs" / "eleven_v3.md")
        self.assertTrue(found.guide.performed)

    def test_a_model_without_its_own_guide_falls_back_to_the_default(self) -> None:
        eleven = 'voice_id = "abc123"\n'
        cases = {
            "elevenlabs": SETTINGS.replace(eleven, eleven + 'model = "eleven_multilingual_v2"\n'),
            "openai-compatible": SETTINGS,
        }
        # ElevenLabs models get the tags as before the guides, with a warning in the guide;
        # an OpenAI-compatible speech API gets none.
        performed = {"elevenlabs": True, "openai-compatible": False}
        for provider, text in cases.items():
            with self.subTest(provider=provider):
                found = speech_settings.load(project(self.root, text, provider))
                self.assertEqual(found.guide.path, self.GUIDES / provider / "default.md")
                self.assertEqual(found.guide.performed, performed[provider])

    def test_the_brand_pack_s_guide_replaces_the_shipped_one(self) -> None:
        eleven = 'voice_id = "abc123"\n'
        text = SETTINGS.replace(eleven, eleven + 'script_guide = "guides/ours.md"\n')
        info = project(self.root, text)
        ours = Path(info["knowledge"]["speech_voice"]["path"]).parent / "guides" / "ours.md"
        ours.parent.mkdir()
        ours.write_text("---\ntags: none\n---\n\nOur way of writing for eleven_v3.\n")
        found = speech_settings.load(info)
        self.assertEqual(found.guide.path, ours)
        self.assertFalse(found.guide.performed)  # the shipped eleven_v3 guide says performed

    def test_a_missing_brand_pack_guide_stops_with_one_line(self) -> None:
        url = 'url = "http://127.0.0.1:2/"\n'
        text = SETTINGS.replace(url, url + 'script_guide = "nowhere.md"\n')
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, text, "openai-compatible"))
        message = str(stop.exception)
        self.assertEqual(len(message.splitlines()), 1)
        self.assertIn("speech-voice.toml: [openai-compatible] script_guide", message)
        self.assertIn("nowhere.md does not exist", message)

    def test_a_guide_without_the_tags_flag_stops_with_one_line(self) -> None:
        eleven = 'voice_id = "abc123"\n'
        text = SETTINGS.replace(eleven, eleven + 'script_guide = "ours.md"\n')
        info = project(self.root, text)
        ours = Path(info["knowledge"]["speech_voice"]["path"]).parent / "ours.md"
        for case, guide in {
            "no front matter": "Our way of writing.\n",
            "no flag": "---\nmodel: eleven_v3\n---\n",
            "another value": "---\ntags: sometimes\n---\n",
        }.items():
            with self.subTest(case=case):
                ours.write_text(guide)
                with self.assertRaises(SystemExit) as stop:
                    speech_settings.load(info)
                message = str(stop.exception)
                self.assertEqual(len(message.splitlines()), 1)
                self.assertIn(f"{ours}: the front matter needs", message)
                self.assertIn("tags: performed", message)
                self.assertIn("tags: none", message)

    def test_the_guide_command_prints_the_path_and_the_content_of_the_guide(self) -> None:
        guides = {"elevenlabs": "eleven_v3.md", "openai-compatible": "default.md"}
        for provider, name in guides.items():
            with self.subTest(provider=provider):
                info = project(self.root, speech=provider)
                out = io.StringIO()
                with (
                    mock.patch.object(speech_settings, "info", lambda info=info: info),
                    contextlib.redirect_stdout(out),
                ):
                    voice.main(["guide"])
                path = self.GUIDES / provider / name
                printed = out.getvalue()
                self.assertTrue(printed.startswith(f"guide: {path}\n"), printed[:200])
                self.assertIn(path.read_text(), printed)


class SecretTest(Folder):
    def test_the_environment_wins_then_the_env_files(self) -> None:
        (self.root / ".env").write_text("VOICE_TEST_KEY='from-file'\n")
        with mock.patch.dict(os.environ, {"VOICE_TEST_KEY": "from-env"}):
            self.assertEqual(speech_providers.secret("VOICE_TEST_KEY", self.root), "from-env")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VOICE_TEST_KEY", None)
            self.assertEqual(speech_providers.secret("VOICE_TEST_KEY", self.root), "from-file")
            self.assertIsNone(speech_providers.secret("VOICE_NOT_THERE", self.root))

    def test_a_missing_key_names_the_variable_only(self) -> None:
        said = {
            "elevenlabs": "elevenlabs /v1/text-to-speech",
            "openai-compatible": "openai-compatible /v1/audio/speech",
        }
        for provider, where in said.items():
            with self.subTest(provider=provider):
                found = speech_settings.load(project(self.root, speech=provider))
                found = dataclasses.replace(
                    found, speech=dataclasses.replace(found.speech, key_env="VOICE_NONE")
                )
                with self.assertRaises(SystemExit) as stop:
                    speech_providers.speech(found, "Hello", 1)
                self.assertEqual(
                    str(stop.exception),
                    f"{where}: VOICE_NONE is missing from the environment and from the .env files "
                    f"of {self.root}",
                )

    def test_show_prints_the_provider_and_its_settings_never_the_keys(self) -> None:
        shown = {
            "elevenlabs": [
                "provider: elevenlabs",
                "voice_id = abc123",
                "model = eleven_v3",
                "output_format = mp3_44100_128",
                "key $ELEVENLABS_API_KEY",
            ],
            "openai-compatible": [
                "provider: openai-compatible",
                "url = http://127.0.0.1:2/",
                "voice = nova",
                "model = tts-1",
                "key $OPENAI_TEST_KEY",
            ],
        }
        keys = {"ELEVENLABS_API_KEY": "s3cr3t-eleven", "OPENAI_TEST_KEY": "s3cr3t-openai"}
        for provider, lines in shown.items():
            with self.subTest(provider=provider):
                found = speech_settings.load(project(self.root, speech=provider))
                out = io.StringIO()
                with mock.patch.dict(os.environ, keys), contextlib.redirect_stdout(out):
                    voice.show(found)
                for line in lines:
                    self.assertIn(line, out.getvalue())
                self.assertNotIn("s3cr3t", out.getvalue())


class Answer(io.BytesIO):
    """What the fake `urllib.request.urlopen` returns: the bytes of the audio."""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class SpeechTest(Folder):
    """The adapters of the Speech Providers, with `urllib.request.urlopen` faked: no network."""

    def spoken(
        self, provider: str, answers: list, settings: str = SETTINGS
    ) -> tuple[bytes, list, str]:
        """The audio of one block, the requests sent and what was printed."""
        sent = []

        def urlopen(request, timeout):
            sent.append(request)
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return Answer(answer)

        found = speech_settings.load(project(self.root, settings, provider))
        keys = {"ELEVENLABS_API_KEY": "eleven-key", "OPENAI_TEST_KEY": "openai-key"}
        out = io.StringIO()
        with (
            mock.patch.dict(os.environ, keys),
            mock.patch("urllib.request.urlopen", urlopen),
            mock.patch("time.sleep"),
            contextlib.redirect_stdout(out),
        ):
            audio = speech_providers.speech(found, "[excited] Hello there.", 7)
        return audio, sent, out.getvalue()

    def test_elevenlabs_posts_the_text_to_the_voice_id(self) -> None:
        audio, [request], _ = self.spoken("elevenlabs", [b"mp3 audio"])
        self.assertEqual(audio, b"mp3 audio")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(
            request.full_url,
            "https://api.elevenlabs.io/v1/text-to-speech/abc123?output_format=mp3_44100_128",
        )
        self.assertEqual(request.get_header("Xi-api-key"), "eleven-key")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(
            json.loads(request.data),
            {
                "text": "[excited] Hello there.",
                "model_id": "eleven_v3",
                "language_code": "en",
                "seed": 7,
            },
        )

    def test_openai_compatible_posts_the_text_to_the_speech_api_without_a_seed(self) -> None:
        audio, [request], _ = self.spoken("openai-compatible", [b"mp3 audio"])
        self.assertEqual(audio, b"mp3 audio")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, "http://127.0.0.1:2/v1/audio/speech")
        self.assertEqual(request.get_header("Authorization"), "Bearer openai-key")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(
            json.loads(request.data),
            {
                "model": "tts-1",
                "voice": "nova",
                "input": "Hello there.",  # its Script Guide says tags: none
                "response_format": "mp3",
            },
        )

    def test_the_retries_and_the_errors_name_the_provider(self) -> None:
        def error(code: int) -> urllib.error.HTTPError:
            return urllib.error.HTTPError("http://x", code, "", None, io.BytesIO(b"busy"))

        said = {
            "elevenlabs": "elevenlabs /v1/text-to-speech",
            "openai-compatible": "openai-compatible /v1/audio/speech",
        }
        for provider, where in said.items():
            with self.subTest(provider=provider):
                audio, sent, printed = self.spoken(provider, [error(503), b"mp3 audio"])
                self.assertEqual((audio, len(sent)), (b"mp3 audio", 2))
                self.assertEqual(printed, f"{where}: HTTP 503 busy, retrying in 2 s\n")
                with self.assertRaises(SystemExit) as stop:
                    self.spoken(provider, [error(401)])
                self.assertEqual(str(stop.exception), f"{where}: HTTP 401 busy")

    def test_the_tags_are_taken_out_when_the_guide_says_the_model_does_not_perform_them(
        self,
    ) -> None:
        eleven = 'voice_id = "abc123"\n'
        other = SETTINGS.replace(eleven, eleven + 'model = "eleven_multilingual_v2"\n')
        ours = SETTINGS.replace(eleven, eleven + 'script_guide = "ours.md"\n')
        guide = self.root / "brand" / "knowledge" / "ours.md"
        guide.parent.mkdir(parents=True)
        guide.write_text("---\ntags: none\n---\n")
        cases = {
            "eleven_v3, tags: performed": ("elevenlabs", SETTINGS, "text"),
            "another model, tags: performed": ("elevenlabs", other, "text"),
            "the brand pack's guide, tags: none": ("elevenlabs", ours, "text"),
            "openai-compatible, tags: none": ("openai-compatible", SETTINGS, "input"),
        }
        sent = {}
        for case, (provider, settings, field_name) in cases.items():
            _, [request], _ = self.spoken(provider, [b"mp3 audio"], settings)
            sent[case] = json.loads(request.data)[field_name]
        self.assertEqual(
            sent,
            {
                "eleven_v3, tags: performed": "[excited] Hello there.",
                "another model, tags: performed": "[excited] Hello there.",
                "the brand pack's guide, tags: none": "Hello there.",
                "openai-compatible, tags: none": "Hello there.",
            },
        )

    def test_openai_compatible_without_key_env_sends_no_key(self) -> None:
        settings = SETTINGS.replace('key_env = "OPENAI_TEST_KEY"\n', "")
        _, [request], _ = self.spoken("openai-compatible", [b"mp3 audio"], settings)
        self.assertIsNone(request.get_header("Authorization"))


def form(request) -> dict[str, bytes]:
    """The fields of a multipart request, by name, with the bytes of the take under `file`."""
    head = f"Content-Type: {request.get_header('Content-type')}\r\n\r\n".encode()
    message = email.message_from_bytes(head + request.data, policy=email.policy.HTTP)
    return {
        part.get_param("name", header="content-disposition"): part.get_payload(decode=True)
        for part in message.iter_parts()
    }


class TranscriptionTest(Folder):
    """The adapter of the Transcription Provider, with `urllib.request.urlopen` faked: no
    network."""

    def heard(
        self, settings: str = SETTINGS, answers: list | None = None, keys: dict | None = None
    ) -> tuple[str, list]:
        """What the provider hears in one take, and the requests sent."""
        sent = []
        answers = [b'{"text": " Hello there. "}'] if answers is None else answers

        def urlopen(request, timeout):
            sent.append(request)
            answer = answers.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            return Answer(answer)

        found = speech_settings.load(project(self.root, settings))
        audio = self.root / "take.wav"
        audio.write_bytes(b"RIFF take")
        with mock.patch.dict(os.environ, keys or {}), mock.patch("urllib.request.urlopen", urlopen):
            text = speech_providers.transcribe(found, audio)
        return text, sent

    def test_the_transcription_provider_is_the_one_of_the_project(self) -> None:
        @dataclasses.dataclass(frozen=True, kw_only=True)
        class Other(speech_providers.OpenAICompatibleTranscription):
            name: typing.ClassVar[str] = "other"

        settings = SETTINGS + '[check.other]\nurl = "http://127.0.0.1:3"\nmodel = "tiny"\n'
        info = project(self.root, settings)
        info["providers"]["transcription"] = "other"
        with mock.patch.dict(speech_providers.TRANSCRIPTION_ADAPTERS, {"other": Other}):
            check = speech_settings.load(info).check
        self.assertEqual(check.provider, "other")
        self.assertEqual(check.transcription, Other(url="http://127.0.0.1:3", model="tiny"))
        # A reelforge older than the [providers] table has the default.
        del info["providers"]
        check = speech_settings.load(info).check
        self.assertEqual(check.provider, "openai-compatible")
        self.assertEqual(check.transcription.url, "http://127.0.0.1:1")
        info["providers"] = {"transcription": "nobody"}
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(info)
        self.assertEqual(
            str(stop.exception),
            "providers.transcription is «nobody», but the voice skill knows only openai-compatible",
        )

    def test_settings_directly_in_check_say_to_move_them_under_the_provider(self) -> None:
        old = SETTINGS.replace(
            '[check.openai-compatible]\nurl = "http://127.0.0.1:1"\n',
            '[check]\nurl = "http://127.0.0.1:1"\nkey_env = "CHECK_TEST_KEY"\n',
        )
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, old))
        message = str(stop.exception)
        self.assertEqual(len(message.splitlines()), 1)
        self.assertIn(
            "speech-voice.toml: url, key_env directly in [check]: move them under "
            "[check.openai-compatible], the section of the Transcription Provider of the project",
            message,
        )

    def test_without_the_section_or_its_url_the_check_is_skipped(self) -> None:
        cases = {
            "no section": SETTINGS.replace(
                '[check.openai-compatible]\nurl = "http://127.0.0.1:1"\n', ""
            ),
            "no url": SETTINGS.replace('url = "http://127.0.0.1:1"\n', 'model = "small"\n'),
            "empty url": SETTINGS.replace('url = "http://127.0.0.1:1"\n', 'url = ""\n'),
        }
        for case, settings in cases.items():
            with self.subTest(case=case):
                with self.assertRaises(speech_providers.Unavailable) as skipped:
                    self.heard(settings, answers=[])
                message = str(skipped.exception)
                self.assertTrue(
                    message.startswith(
                        "openai-compatible /v1/audio/transcriptions: no url in "
                        "[check.openai-compatible] of "
                    ),
                    message,
                )
                self.assertIn("speech-voice.toml", message)

    def test_the_template_s_placeholder_url_stops(self) -> None:
        settings = SETTINGS.replace('url = "http://127.0.0.1:1"\n', 'url = "<the server>"\n')
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, settings))
        self.assertIn(
            "[check.openai-compatible] url is still the template's placeholder", str(stop.exception)
        )

    def test_a_provider_section_that_is_not_a_table_stops(self) -> None:
        settings = SETTINGS.replace(
            '[check.openai-compatible]\nurl = "http://127.0.0.1:1"\n\n[check.same]\n',
            '[check]\nopenai-compatible = "http://127.0.0.1:1"\n\n[check.same]\n',
        )
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, settings))
        message = str(stop.exception)
        self.assertEqual(len(message.splitlines()), 1)
        self.assertIn("speech-voice.toml: [check.openai-compatible] is not a table", message)

    def test_the_messages_name_the_provider(self) -> None:
        where = "openai-compatible /v1/audio/transcriptions"
        busy = urllib.error.HTTPError("http://x", 503, "", None, io.BytesIO(b"busy"))
        cases = {
            "HTTP": ([busy], {}, f"{where}: HTTP 503 busy"),
            "unreachable": (
                [urllib.error.URLError("refused")],
                {},
                f"{where}: unreachable (refused)",
            ),
            "timeout": ([TimeoutError()], {}, f"{where}: no answer in 900 s"),
        }
        for case, (answers, keys, said) in cases.items():
            with self.subTest(case=case):
                with self.assertRaises(speech_providers.Unavailable) as off:
                    self.heard(answers=answers, keys=keys)
                self.assertEqual(str(off.exception), said)
        settings = SETTINGS.replace(
            'url = "http://127.0.0.1:1"\n', 'url = "http://127.0.0.1:1"\nkey_env = "CHECK_NONE"\n'
        )
        with self.assertRaises(speech_providers.Unavailable) as off:
            self.heard(settings, answers=[])
        self.assertEqual(
            str(off.exception),
            f"{where}: CHECK_NONE is missing from the environment and from the .env files of "
            f"{self.root}",
        )

    def test_openai_compatible_posts_the_take_to_the_transcription_api(self) -> None:
        text, [request] = self.heard()
        self.assertEqual(text, "Hello there.")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, "http://127.0.0.1:1/v1/audio/transcriptions")
        self.assertIsNone(request.get_header("Authorization"))  # no key_env, no key
        self.assertEqual(
            form(request),
            {
                "model": b"small",
                "language": b"en",
                "response_format": b"json",
                "file": b"RIFF take",
            },
        )

    def test_openai_compatible_sends_the_bearer_key_of_key_env(self) -> None:
        settings = SETTINGS.replace(
            'url = "http://127.0.0.1:1"\n',
            'url = "http://127.0.0.1:1/"\nmodel = "large-v3"\nkey_env = "CHECK_TEST_KEY"\n',
        )
        _, [request] = self.heard(settings, keys={"CHECK_TEST_KEY": "check-key"})
        self.assertEqual(request.full_url, "http://127.0.0.1:1/v1/audio/transcriptions")
        self.assertEqual(request.get_header("Authorization"), "Bearer check-key")
        self.assertEqual(form(request)["model"], b"large-v3")

    def timed(self, answers: list, settings: str = SETTINGS) -> tuple[list | None, list]:
        """The word timings the provider gives for voice.wav, and the requests sent."""
        sent = []

        def urlopen(request, timeout):
            sent.append(request)
            answer = answers.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            return Answer(answer)

        found = speech_settings.load(project(self.root, settings))
        audio = self.root / "voice.wav"
        audio.write_bytes(b"RIFF voice")
        with mock.patch("urllib.request.urlopen", urlopen):
            return speech_providers.timed_words(found, audio), sent

    def test_openai_compatible_times_the_words_of_the_whole_voice(self) -> None:
        answer = {
            "text": "Hello there.",
            "words": [
                {"word": "Hello", "start": 0.12, "end": 0.5},
                {"word": "there.", "start": 0.61, "end": 1.0049},
            ],
        }
        words, [request] = self.timed([json.dumps(answer).encode()])
        self.assertEqual(
            words,
            [
                {"word": "Hello", "start": 0.12, "end": 0.5},
                {"word": "there.", "start": 0.61, "end": 1.005},
            ],
        )
        self.assertEqual(request.full_url, "http://127.0.0.1:1/v1/audio/transcriptions")
        self.assertEqual(
            form(request),
            {
                "model": b"small",
                "language": b"en",
                "response_format": b"verbose_json",
                "timestamp_granularities[]": b"word",
                "file": b"RIFF voice",
            },
        )

    def test_the_word_timings_can_be_turned_off_in_the_voice_file(self) -> None:
        on = speech_settings.load(project(self.root)).check
        self.assertTrue(on.words)
        off = SETTINGS.replace(
            "[check.openai-compatible]\n", "[check]\nwords = false\n\n[check.openai-compatible]\n"
        )
        words, sent = self.timed([b'{"words": []}'], off)
        self.assertIsNone(words)
        self.assertEqual(sent, [])
        wrong = off.replace("words = false", 'words = "no"')
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, wrong))
        message = str(stop.exception)
        self.assertIn("speech-voice.toml: [check] words is true or false", message)
        self.assertEqual(len(message.splitlines()), 1)

    def test_a_provider_that_cannot_time_words_gives_none(self) -> None:
        busy = urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b"no verbose_json"))
        for answers in ([b'{"text": "Hello there."}'], [busy], [b"not json"]):
            with self.subTest(answers=answers):
                self.assertIsNone(self.timed(answers)[0])


class ShowTest(Folder):
    def shown(self, settings: str) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            voice.show(speech_settings.load(project(self.root, settings)))
        return out.getvalue()

    def test_show_prints_synthetic_when_it_is_set(self) -> None:
        self.assertIn("synthetic: true", self.shown(SETTINGS))
        self.assertIn("synthetic: false", self.shown(SETTINGS.replace("= true", "= false")))
        printed = self.shown(
            SETTINGS.replace("synthetic = true", "").replace(
                'ai_disclosure = "The voice is AI-generated."', ""
            )
        )
        self.assertNotIn("synthetic", printed)
        self.assertNotIn("None", printed)

    def test_show_prints_the_transcription_provider_and_its_settings_never_the_keys(self) -> None:
        settings = SETTINGS.replace(
            'url = "http://127.0.0.1:1"\n',
            'url = "http://127.0.0.1:1"\nkey_env = "CHECK_TEST_KEY"\n',
        )
        with mock.patch.dict(os.environ, {"CHECK_TEST_KEY": "s3cr3t-check"}):
            printed = self.shown(settings)
        self.assertIn(
            "transcription: openai-compatible, url = http://127.0.0.1:1, model = small, "
            "key $CHECK_TEST_KEY\n",
            printed,
        )
        self.assertNotIn("s3cr3t", printed)
        self.assertIn(
            "transcription: openai-compatible, url = http://127.0.0.1:1, model = small, no key\n",
            self.shown(SETTINGS),
        )
        skipped = self.shown(SETTINGS.replace('url = "http://127.0.0.1:1"\n', ""))
        self.assertIn(
            "transcription: openai-compatible, no url in [check.openai-compatible]: "
            "the check is skipped\n",
            skipped,
        )


class WordsTest(unittest.TestCase):
    def test_tags_are_not_said(self) -> None:
        self.assertEqual(
            speech_providers.spoken("[excited] Hello! [short pause] Bye."), "Hello! Bye."
        )

    def test_accents_case_and_same_spellings_do_not_count(self) -> None:
        same = {"start-up": "startup"}
        self.assertEqual(voice.words("Una Start-up è qui", same), ["una", "startup", "e", "qui"])


class DisclosureTest(Folder):
    def test_the_caption_must_carry_the_ai_line(self) -> None:
        found = speech_settings.load(project(self.root))
        caption = self.root / "caption.txt"
        caption.write_text("A post.\nThe voice is AI-generated.\n#tag")
        with contextlib.redirect_stdout(io.StringIO()):
            voice.disclosure(found, str(caption))
        caption.write_text("A post.\n#tag")
        with self.assertRaises(SystemExit) as stop:
            voice.disclosure(found, str(caption))
        self.assertIn("The voice is AI-generated.", str(stop.exception))

    def test_without_an_ai_line_there_is_no_disclosure_to_check(self) -> None:
        text = SETTINGS.replace('ai_disclosure = "The voice is AI-generated."', "")
        found = speech_settings.load(project(self.root, text))
        caption = self.root / "caption.txt"
        caption.write_text("A post.\n#tag")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            voice.disclosure(found, str(caption))  # no SystemExit: exit status 0
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        self.assertIn("no disclosure to check", out.getvalue())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class LinesTest(Folder):
    SCRIPT = {"tags": ["[excited] Hello there.", "[warm] Goodbye."], "pauses": [0.3, 0.0]}

    def setUp(self) -> None:
        super().setUp()
        self.tone = self.root / "tone.mp3"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.6",
             "-c:a", "libmp3lame", str(self.tone)],
            check=True,
        )  # fmt: skip
        self.calls: list[tuple[str, int]] = []
        self.folder = self.root / "voices"
        self.folder.mkdir()
        (self.folder / "script.json").write_text(json.dumps(self.SCRIPT))

    def run_lines(self, found, hears, words=None) -> str:
        def speech(_voice, text, seed):
            self.calls.append((text, seed))
            return self.tone.read_bytes()

        out = io.StringIO()
        with (
            mock.patch.object(speech_providers, "speech", speech),
            mock.patch.object(speech_providers, "transcribe", hears),
            mock.patch.object(speech_providers, "timed_words", lambda *_: words),
            contextlib.redirect_stdout(out),
        ):
            voice.lines(found, str(self.folder / "script.json"), str(self.folder))
        return out.getvalue()

    def test_the_first_recognised_seed_is_kept(self) -> None:
        found = speech_settings.load(project(self.root))
        heard = iter(["Hello hair.", "Hello there.", "Goodbye."])
        self.run_lines(found, lambda *_: next(heard))
        self.assertEqual([seed for _, seed in self.calls], [1, 2, 1])
        self.assertEqual(self.calls[0][0], "[excited] Hello there.")  # tags go to the model
        for name in ("line-1.wav", "line-2.wav", "voice.wav", "voice.mp3", "timings.json"):
            self.assertTrue((self.folder / name).is_file(), name)
        timings = json.loads((self.folder / "timings.json").read_text())
        self.assertEqual([t["text"] for t in timings], ["Hello there.", "Goodbye."])
        self.assertLess(timings[0]["end"], timings[1]["start"])
        # The provider did not time the words: the blocks are as before.
        self.assertEqual([sorted(t) for t in timings], [["end", "n", "start", "text"]] * 2)

    def test_the_words_the_provider_times_go_to_their_block(self) -> None:
        found = speech_settings.load(project(self.root))
        timed = [
            {"word": "Hello", "start": 0.05, "end": 0.3},
            {"word": "there.", "start": 0.32, "end": 0.55},
            {"word": "Goodbye.", "start": 1.0, "end": 1.4},
        ]
        self.run_lines(found, lambda *_: "Hello there. Goodbye.", timed)
        timings = json.loads((self.folder / "timings.json").read_text())
        self.assertEqual([t["words"] for t in timings], [timed[:2], timed[2:]])

    def test_without_the_transcription_provider_the_first_take_is_kept_and_said(self) -> None:
        found = speech_settings.load(project(self.root))

        def off(*_):
            raise speech_providers.Unavailable("openai-compatible: server off")

        printed = self.run_lines(found, off)
        self.assertEqual([seed for _, seed in self.calls], [1, 1])
        self.assertIn(
            "Transcription Provider unavailable (openai-compatible: server off): no check", printed
        )
        self.assertTrue((self.folder / "voice.wav").is_file())

    def test_a_second_run_skips_the_blocks_already_made(self) -> None:
        found = speech_settings.load(project(self.root))
        self.run_lines(found, lambda _v, _p: "Hello there. Goodbye.")
        self.calls.clear()
        printed = self.run_lines(found, lambda *_: "")
        self.assertEqual(self.calls, [])
        self.assertIn("1 already done: line-1.wav", printed)

    def test_the_names_of_the_settings_are_used(self) -> None:
        names = '[files]\nvoice = "voce"\ntimings = "tempi.json"\nline = "riga"\ntakes = "prove"\n'
        found = speech_settings.load(project(self.root, SETTINGS + names))
        self.run_lines(found, lambda *_: "Hello there. Goodbye.")
        for name in ("riga-1.wav", "voce.wav", "voce.mp3", "tempi.json", "prove/riga-1-1.mp3"):
            self.assertTrue((self.folder / name).is_file(), name)
        self.assertFalse((self.folder / "voice.wav").exists())

    def test_a_provider_without_seeds_makes_one_take_per_seed(self) -> None:
        found = speech_settings.load(project(self.root, speech="openai-compatible"))
        sent = []

        def urlopen(request, timeout):
            sent.append(json.loads(request.data))
            return Answer(self.tone.read_bytes())

        out = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"OPENAI_TEST_KEY": "openai-key"}),
            mock.patch("urllib.request.urlopen", urlopen),
            mock.patch.object(speech_providers, "transcribe", lambda *_: "Something else."),
            mock.patch.object(speech_providers, "timed_words", lambda *_: None),
            contextlib.redirect_stdout(out),
        ):
            voice.lines(found, str(self.folder / "script.json"), str(self.folder))
        self.assertEqual(len(sent), 6)  # three seeds for each of the two blocks
        self.assertTrue(all("seed" not in body for body in sent))
        for n in (1, 2):
            for seed in (1, 2, 3):
                self.assertTrue((self.folder / "takes" / f"line-{n}-{seed}.mp3").is_file())
