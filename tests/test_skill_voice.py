"""The scripts of the `voice` skill (skills/voice/scripts/, #419): the voice comes from the file of
`[knowledge].speech_voice`, where `synthetic` and the AI line are optional; the keys come from the
environment or the project's .env files and are never printed; `lines` keeps the first seed that
Whisper recognises, keeps the paid audio when Whisper does not answer, skips the blocks already
made and writes the whole voice with the names of the settings.

The providers are replaced by fakes: no network, no credits. The audio steps need ffmpeg and are
skipped without it."""

import contextlib
import dataclasses
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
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
voice_id = "abc123"
synthetic = true
ai_disclosure = "The voice is AI-generated."
seeds = [1, 2, 3]

[check]
url = "http://127.0.0.1:1"

[check.same]
"start-up" = "startup"
"""


def project(root: Path, settings: str | None = SETTINGS) -> dict:
    """The `reelforge info --json` of a project with the voice settings `settings`."""
    file = root / "brand" / "knowledge" / "speech-voice.toml"
    if settings is not None:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(settings)
    return {
        "root": str(root),
        "page": {"language": "en"},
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
        self.assertEqual((found.name, found.voice_id), ("Test Voice", "abc123"))
        self.assertEqual(found.language, "en")
        self.assertEqual(found.model, "eleven_v3")
        self.assertEqual(found.key_env, "ELEVENLABS_API_KEY")
        self.assertEqual(found.seeds, (1, 2, 3))
        self.assertEqual(found.check.same, {"start-up": "startup"})
        self.assertEqual(found.names, speech_settings.NAMES)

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

    def test_the_template_is_valid_once_its_voice_id_is_filled_in(self) -> None:
        template = speech_settings.TEMPLATE.read_text()
        with self.assertRaises(SystemExit) as stop:
            speech_settings.load(project(self.root, template))
        self.assertIn("voice_id is still the template's placeholder", str(stop.exception))
        filled = template.replace("<the voice id>", "abc123")
        found = speech_settings.load(project(self.root, filled))
        self.assertIsNone(found.check.url)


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
        found = dataclasses.replace(speech_settings.load(project(self.root)), key_env="VOICE_NONE")
        with self.assertRaises(SystemExit) as stop:
            speech_providers.speech(found, "Hello", 1)
        self.assertIn("VOICE_NONE", str(stop.exception))

    def test_show_prints_the_variable_never_the_value(self) -> None:
        found = speech_settings.load(project(self.root))
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": "s3cr3t-value"}):
            with contextlib.redirect_stdout(out):
                voice.show(found)
        self.assertIn("$ELEVENLABS_API_KEY", out.getvalue())
        self.assertNotIn("s3cr3t-value", out.getvalue())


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


class WordsTest(unittest.TestCase):
    def test_tags_are_not_said(self) -> None:
        self.assertEqual(voice.spoken("[excited] Hello! [short pause] Bye."), "Hello! Bye.")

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

    def run_lines(self, found, hears) -> str:
        def speech(_voice, text, seed):
            self.calls.append((text, seed))
            return self.tone.read_bytes()

        out = io.StringIO()
        with (
            mock.patch.object(speech_providers, "speech", speech),
            mock.patch.object(speech_providers, "transcribe", hears),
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

    def test_without_whisper_the_first_take_is_kept_and_said(self) -> None:
        found = speech_settings.load(project(self.root))

        def off(*_):
            raise speech_providers.Unavailable("server off")

        printed = self.run_lines(found, off)
        self.assertEqual([seed for _, seed in self.calls], [1, 1])
        self.assertIn("Whisper unavailable (server off)", printed)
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
