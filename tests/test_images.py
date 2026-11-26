"""Images generated with the project's Image Provider: Codex and a ChatGPT subscription, with a
fake `codex` on the PATH, or an OpenAI-compatible server, with a fake `urllib.request.urlopen`: no
network and no quota in the tests."""

import base64
import contextlib
import email.parser
import http.client
import io
import json
import os
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from reelforge import config, images

# The fake codex: answers `login status` with FAKE_LOGIN, and for `exec` records the arguments and
# whether stdin is closed (/dev/null) in FAKE_LOG, then writes the requested image into the folder
# of -C, except with FAKE_REFUSE, when it answers like Codex with its quota used up.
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


# A project with no [providers]: its Image Provider is the default, codex.
PROJECT = """
[folders]
content = "content"
renders = "out"
examples = "examples"
brand = "brand"

[states]
drafts = "drafts"
approved = "approved"
published = "published"

[page]
type = "educational"
language = "en"
formats = ["image"]
"""


class FakeCodexTest(unittest.TestCase):
    """A temporary folder with the fake `codex` on the PATH, a reference image, `out` and a
    project, the current folder, whose reelforge.toml is PROJECT followed by `providers`."""

    providers = ""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = (self.tmp / "project").resolve()
        self.root.mkdir()
        self.write_project()
        self.enterContext(contextlib.chdir(self.root))
        self.addCleanup(config.project.cache_clear)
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

    def write_project(self, extra: str = "") -> None:
        (self.root / "reelforge.toml").write_text(PROJECT + self.providers + extra)
        # The configuration is read once per process: read it again, from this file.
        config.project.cache_clear()

    def calls(self) -> list[dict]:
        return json.loads(self.log.read_text()) if self.log.exists() else []


class GenerateTest(FakeCodexTest):
    """The default Image Provider, codex, in a project that chooses none."""

    def generate(self, **environment: str) -> Path:
        with mock.patch.dict(os.environ, self.environment | environment):
            return images.generate("Una forbice", [self.reference], "forbici", self.out)

    def test_codex_draws_the_image_into_out(self) -> None:
        image = self.generate()
        self.assertEqual(image, self.out / "forbici.png")
        self.assertEqual(image.read_bytes(), b"\x89PNG fake")
        [call] = self.calls()
        # With stdin open, in the background `codex exec` waits for more input and never starts.
        self.assertTrue(call["stdin_closed"])
        args = call["args"]
        self.assertEqual(args[0], "exec")
        self.assertEqual(args[args.index("-i") + 1], str(self.reference))
        prompt = next(arg for arg in args if "Una forbice" in arg)
        self.assertIn("image.png", prompt)

    def test_codex_is_the_one_the_project_chooses(self) -> None:
        self.write_project('\n[providers]\nimages = "codex"\n')
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("no image API")):
            image = self.generate()
        self.assertEqual(image.read_bytes(), b"\x89PNG fake")
        self.assertEqual(len(self.calls()), 1)

    def test_a_login_with_an_api_key_stops_before_spending(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_LOGIN="Logged in using an API key - sk-proj-***")
        self.assertIn("codex login", str(stop.exception.code))
        self.assertEqual(self.calls(), [])

    def test_an_api_key_in_the_environment_never_reaches_codex(self) -> None:
        # With a key in the environment `codex exec` would use it, and every image would cost money.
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


# The openai-compatible Image Provider chosen, with its settings.
OPENAI_COMPATIBLE = """
[providers]
images = "openai-compatible"

[images.openai-compatible]
url = "http://images.test/"
model = "gpt-image-1"
key_env = "IMAGES_TEST_KEY"
"""
# The image the fake server draws.
PNG = b"\x89PNG drawn by the server"


class Dropped(io.BytesIO):
    """An answer whose connection drops while its body is read."""

    def read(self, size: int | None = -1) -> bytes:
        raise ConnectionResetError(54, "Connection reset by peer")


class OpenAICompatibleTest(FakeCodexTest):
    """The openai-compatible Image Provider, chosen in the reelforge.toml of a temporary project,
    with `urllib.request.urlopen` faked and the fake `codex` still on the PATH."""

    providers = OPENAI_COMPATIBLE

    def setUp(self) -> None:
        super().setUp()
        self.environment["IMAGES_TEST_KEY"] = "sk-test"
        self.requests: list = []
        self.answer: object = json.dumps({"data": [{"b64_json": base64.b64encode(PNG).decode()}]})
        # The files the server links in its answer, by address: their bytes or how they fail.
        self.files: dict[str, object] = {}

    def urlopen(self, request, timeout):
        self.requests.append(request)
        answer = self.files.get(request.full_url, self.answer)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, io.IOBase):
            return answer
        return io.BytesIO(answer if isinstance(answer, bytes) else answer.encode())

    def generate(self, references: list[Path] | None = None, **environment: str) -> Path:
        with (
            mock.patch.dict(os.environ, self.environment | environment),
            mock.patch("urllib.request.urlopen", self.urlopen),
        ):
            if not environment.get("IMAGES_TEST_KEY", "set"):
                del os.environ["IMAGES_TEST_KEY"]
            return images.generate(
                "A pair of scissors",
                [self.reference] if references is None else references,
                "scissors",
                self.out,
            )

    def form(self, request) -> dict[str, list[bytes]]:
        """The parts of a multipart request, by name."""
        head = f"Content-Type: {request.get_header('Content-type')}\r\n\r\n".encode()
        message = email.parser.BytesParser().parsebytes(head + request.data)
        parts: dict[str, list[bytes]] = {}
        for part in message.get_payload():
            parts.setdefault(part.get_param("name", header="content-disposition"), []).append(
                part.get_payload(decode=True)
            )
        return parts

    def test_with_references_it_asks_for_an_edit_and_saves_the_png(self) -> None:
        other = self.tmp / "meme.png"
        other.write_bytes(b"PNG template")
        image = self.generate([self.reference, other])
        self.assertEqual(image, self.out / "scissors.png")
        self.assertEqual(image.read_bytes(), PNG)
        [request] = self.requests
        self.assertEqual(request.full_url, "http://images.test/v1/images/edits")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer sk-test")
        self.assertEqual(
            self.form(request),
            {
                "model": [b"gpt-image-1"],
                "prompt": [b"A pair of scissors"],
                "n": [b"1"],
                "image[]": [b"RIFF fake", b"PNG template"],
            },
        )
        # The project chose openai-compatible: Codex is never run.
        self.assertEqual(self.calls(), [])

    def test_without_references_it_asks_for_a_generation_with_the_size(self) -> None:
        self.write_project('size = "1024x1536"\n')
        image = self.generate([])
        self.assertEqual(image.read_bytes(), PNG)
        [request] = self.requests
        self.assertEqual(request.full_url, "http://images.test/v1/images/generations")
        self.assertEqual(request.get_header("Authorization"), "Bearer sk-test")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(
            json.loads(request.data),
            {
                "model": "gpt-image-1",
                "prompt": "A pair of scissors",
                "n": 1,
                "size": "1024x1536",
            },
        )

    def test_an_answer_with_a_link_instead_of_the_image_is_downloaded(self) -> None:
        # The dall-e models answer with a link unless asked for base64, which the gpt-image models
        # refuse to be asked: the request asks for neither, and either answer is saved.
        link = "http://files.test/drawn.png"
        self.answer = json.dumps({"data": [{"url": link}]})
        self.files[link] = PNG
        image = self.generate([])
        self.assertEqual(image.read_bytes(), PNG)
        api, download = self.requests
        self.assertNotIn("response_format", json.loads(api.data))
        self.assertEqual(download.full_url, link)
        # The link is not the provider's API: the key stays with the provider.
        self.assertIsNone(download.get_header("Authorization"))

    def test_the_key_comes_from_the_env_files_of_the_project_and_is_never_printed(self) -> None:
        (self.root / ".env.local").write_text("IMAGES_TEST_KEY=sk-from-file\n")
        self.generate(IMAGES_TEST_KEY="")
        self.assertEqual(self.requests[0].get_header("Authorization"), "Bearer sk-from-file")
        # Without the key anywhere it stops naming the variable, before any request.
        (self.root / ".env.local").unlink()
        self.requests.clear()
        with self.assertRaises(SystemExit) as stop:
            self.generate(IMAGES_TEST_KEY="")
        self.assertEqual(
            stop.exception.code,
            f"openai-compatible /v1/images/edits: IMAGES_TEST_KEY is missing from the "
            f"environment and from the .env files of {self.root}",
        )
        self.assertEqual(self.requests, [])

    def test_from_a_worktree_the_key_comes_from_the_env_files_of_the_main_checkout(self) -> None:
        main, worktree = self.tmp / "main", self.tmp / "worktree"
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com"]
        subprocess.run([*git, "init", "-q", str(main)], check=True)
        subprocess.run(
            [*git, "-C", str(main), "commit", "-q", "--allow-empty", "-m", "start"], check=True
        )
        subprocess.run([*git, "-C", str(main), "worktree", "add", "-q", str(worktree)], check=True)
        (main / ".env.local").write_text("IMAGES_TEST_KEY=sk-from-the-main-checkout\n")
        self.root = worktree.resolve()
        self.write_project()
        with contextlib.chdir(self.root):
            self.generate(IMAGES_TEST_KEY="")
        self.assertEqual(
            self.requests[0].get_header("Authorization"), "Bearer sk-from-the-main-checkout"
        )

    def test_a_failed_request_stops_in_one_line_and_writes_nothing(self) -> None:
        url = "http://images.test/v1/images/generations"
        failures = {
            "HTTP 400 bad prompt": urllib.error.HTTPError(
                url, 400, "Bad Request", {}, io.BytesIO(b"bad prompt")
            ),
            "unreachable (Name or service not known)": urllib.error.URLError(
                "Name or service not known"
            ),
            f"no answer in {images.TIMEOUT} s": TimeoutError(),
            "no image in the answer": json.dumps({"data": []}),
            # The connection drops before the answer, or while its body is read.
            "connection lost (Remote end closed connection without response)": (
                http.client.RemoteDisconnected("Remote end closed connection without response")
            ),
            "connection lost ([Errno 54] Connection reset by peer)": Dropped(),
        }
        for problem, answer in failures.items():
            with self.subTest(problem=problem):
                self.answer = answer
                with self.assertRaises(SystemExit) as stop:
                    self.generate([])
                self.assertEqual(
                    stop.exception.code, f"openai-compatible /v1/images/generations: {problem}"
                )
                self.assertNotIn("sk-test", stop.exception.code)
                self.assertFalse(self.out.exists())

    def test_a_failed_download_of_the_link_stops_in_one_line_and_writes_nothing(self) -> None:
        link = "http://files.test/drawn.png"
        self.answer = json.dumps({"data": [{"url": link}]})
        self.files[link] = urllib.error.HTTPError(link, 404, "Not Found", {}, io.BytesIO(b"gone"))
        with self.assertRaises(SystemExit) as stop:
            self.generate([])
        self.assertEqual(
            stop.exception.code, "openai-compatible /v1/images/generations: HTTP 404 gone"
        )
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
