"""The montage skill: its words.py turns a whisper-cli transcription into words.json (S3, S9)."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "montage" / "scripts" / "words.py"


def words_module():
    spec = importlib.util.spec_from_file_location("montage_words", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FromWhisperTest(unittest.TestCase):
    def test_words_in_seconds_without_empty_segments_and_monotonic(self) -> None:
        data = {
            "transcription": [
                {"text": "", "offsets": {"from": 0, "to": 70}},
                {"text": " Oh", "offsets": {"from": 70, "to": 280}},
                {"text": " senti,", "offsets": {"from": 280, "to": 1080}},
                {"text": " ti", "offsets": {"from": 1000, "to": 1140}},
            ]
        }
        self.assertEqual(
            words_module().from_whisper(data),
            [
                {"word": "Oh", "start": 0.07, "end": 0.28},
                {"word": "senti,", "start": 0.28, "end": 1.08},
                {"word": "ti", "start": 1.08, "end": 1.14},
            ],
        )


class CommandTest(unittest.TestCase):
    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
        )

    def test_stops_without_voice_wav(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_script(folder)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reelforge montage assemble", result.stderr)

    def test_keeps_an_existing_words_json(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            post = Path(folder)
            (post / "voices").mkdir()
            (post / "voices" / "voice.wav").write_bytes(b"")
            (post / "words.json").write_text(json.dumps([{"word": "a", "start": 0, "end": 1}]))
            result = self.run_script(folder)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--force", result.stderr)
            self.assertEqual(json.loads((post / "words.json").read_text())[0]["word"], "a")


if __name__ == "__main__":
    unittest.main()
