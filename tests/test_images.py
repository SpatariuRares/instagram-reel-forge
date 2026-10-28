"""Le immagini generate con Codex e l'abbonamento a ChatGPT, con un finto `codex` nel PATH: niente
rete né quota nei test."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from auxio_social import images

# Il finto codex: risponde a `login status` con FAKE_LOGIN, e per `exec` annota gli argomenti e
# se stdin è chiuso (/dev/null) in FAKE_LOG, poi scrive l'immagine chiesta nella cartella di -C,
# tranne con FAKE_REFUSE, quando risponde come Codex a quota finita.
FAKE_CODEX = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
if args[:2] == ["login", "status"]:
    print(os.environ["FAKE_LOGIN"])
    sys.exit(0)
null = os.stat("/dev/null")
stdin = os.fstat(0)
calls = Path(os.environ["FAKE_LOG"])
seen = json.loads(calls.read_text()) if calls.exists() else []
closed = (stdin.st_rdev, stdin.st_ino) == (null.st_rdev, null.st_ino)
keys = [key for key in ("OPENAI_API_KEY", "CODEX_API_KEY") if key in os.environ]
seen.append({"args": args, "stdin_closed": closed, "api_keys": keys})
calls.write_text(json.dumps(seen))
if os.environ.get("FAKE_REFUSE"):
    print("You've hit your usage limit. Try again later.")
    sys.exit(1)
Path(args[args.index("-C") + 1], "image.png").write_bytes(b"\\x89PNG fake")
"""


class GenerateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        codex = bin_dir / "codex"
        codex.write_text(FAKE_CODEX)
        codex.chmod(0o755)
        self.log = self.tmp / "calls.json"
        self.reference = self.tmp / "foglio.webp"
        self.reference.write_bytes(b"RIFF fake")
        self.out = self.tmp / "out"
        self.environment = {
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FAKE_LOG": str(self.log),
            "FAKE_LOGIN": "Logged in using ChatGPT",
        }

    def generate(self, **environment: str) -> Path:
        with mock.patch.dict(os.environ, self.environment | environment):
            return images.generate("Una forbice", [self.reference], "forbici", self.out)

    def calls(self) -> list[dict]:
        return json.loads(self.log.read_text()) if self.log.exists() else []

    def test_codex_draws_the_image_into_out(self) -> None:
        image = self.generate()
        self.assertEqual(image, self.out / "forbici.png")
        self.assertEqual(image.read_bytes(), b"\x89PNG fake")
        [call] = self.calls()
        # Con stdin aperto, in background `codex exec` aspetta altro input e non parte mai.
        self.assertTrue(call["stdin_closed"])
        args = call["args"]
        self.assertEqual(args[0], "exec")
        self.assertEqual(args[args.index("-i") + 1], str(self.reference))
        prompt = next(arg for arg in args if "Una forbice" in arg)
        self.assertIn("image.png", prompt)

    def test_a_login_with_an_api_key_stops_before_spending(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_LOGIN="Logged in using an API key - sk-proj-***")
        self.assertIn("codex login", str(stop.exception.code))
        self.assertEqual(self.calls(), [])

    def test_an_api_key_in_the_environment_never_reaches_codex(self) -> None:
        # Con una chiave nell'ambiente `codex exec` la userebbe, e ogni immagine si pagherebbe.
        self.generate(OPENAI_API_KEY="sk-test", CODEX_API_KEY="sk-test")
        [call] = self.calls()
        self.assertEqual(call["api_keys"], [])

    def test_a_logged_out_codex_stops_before_spending(self) -> None:
        with self.assertRaises(SystemExit):
            self.generate(FAKE_LOGIN="Not logged in. Run codex login to use ChatGPT")
        self.assertEqual(self.calls(), [])

    def test_a_name_that_is_not_a_plain_word_stops_before_spending(self) -> None:
        with mock.patch.dict(os.environ, self.environment), self.assertRaises(SystemExit):
            images.generate("Una forbice", [], "eu/bandiera", self.out)
        self.assertEqual(self.calls(), [])

    def test_without_codex_it_says_what_is_missing(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate(PATH=str(self.tmp / "vuota"))
        self.assertIn("Codex", str(stop.exception.code))

    def test_an_image_never_drawn_stops_with_the_answer_of_codex(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_REFUSE="1")
        self.assertIn("usage limit", str(stop.exception.code))
        self.assertFalse((self.out / "forbici.png").exists())


if __name__ == "__main__":
    unittest.main()
