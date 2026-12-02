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
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from reelforge import config, images

from .examples import work_in

# The fake codex: answers `login status` with FAKE_LOGIN, and for `exec` records the arguments and
# whether stdin is closed (/dev/null) in FAKE_LOG, then writes the requested image into the folder
# of -C, except with FAKE_REFUSE, when it answers like Codex with its quota used up, and with
# FAKE_SYMLINK, when the image is a link to that file.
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
if link := os.environ.get("FAKE_SYMLINK"):
    Path(args[args.index("-C") + 1], "image.png").symlink_to(link)
    sys.exit(0)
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
        work_in(self, self.root)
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

    def test_an_image_that_is_a_link_is_never_read(self) -> None:
        secret = self.tmp / "secret.txt"
        secret.write_text("not an image")
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_SYMLINK=str(secret))
        self.assertTrue(str(stop.exception.code).startswith("Codex did not draw forbici:"))
        self.assertFalse((self.out / "forbici.png").exists())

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


# The fake agy, the Antigravity CLI: records its arguments, its folder, whether stdin is closed,
# which Google keys reach it and the files of its folder in FAKE_AGY_LOG, then answers like
# `agy -p --output-format json`. It writes the image into its current folder, except: with
# FAKE_AGY_LOGGED_OUT it asks for the browser login on stderr and waits, as a logged-out agy does;
# with FAKE_AGY_ERROR it answers with that error; with FAKE_AGY_NOTHING it answers SUCCESS without
# drawing; with FAKE_AGY_SYMLINK the image is a link to that file; FAKE_AGY_SLEEP waits that many
# seconds before answering and FAKE_AGY_SAY is its answer.
FAKE_AGY = """#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path

args = sys.argv[1:]
null = os.stat("/dev/null")
stdin = os.fstat(0)
calls = Path(os.environ["FAKE_AGY_LOG"])
seen = json.loads(calls.read_text()) if calls.exists() else []
closed = (stdin.st_rdev, stdin.st_ino) == (null.st_rdev, null.st_ino)
keys = [key for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY") if key in os.environ]
copied = sorted(str(path) for path in Path.cwd().rglob("*") if path.is_file())
seen.append(
    {"args": args, "cwd": os.getcwd(), "stdin_closed": closed, "api_keys": keys, "files": copied}
)
calls.write_text(json.dumps(seen))
if os.environ.get("FAKE_AGY_LOGGED_OUT"):
    print("Authentication required. Please visit the URL to log in:", file=sys.stderr, flush=True)
    print("  https://accounts.google.com/o/oauth2/auth?fake", file=sys.stderr, flush=True)
    time.sleep(30)
    sys.exit(1)
time.sleep(float(os.environ.get("FAKE_AGY_SLEEP", "0")))
if error := os.environ.get("FAKE_AGY_ERROR"):
    print(json.dumps({"conversation_id": "", "status": "ERROR", "response": "", "error": error}))
    sys.exit(1)
if link := os.environ.get("FAKE_AGY_SYMLINK"):
    Path("image.png").symlink_to(link)
elif not os.environ.get("FAKE_AGY_NOTHING"):
    Path("image.png").write_bytes(b"\\x89PNG agy")
said = os.environ.get("FAKE_AGY_SAY", "Generated image.png")
print(json.dumps({"conversation_id": "c", "status": "SUCCESS", "response": said}))
"""


class FakeAgyTest(FakeCodexTest):
    """The fake `agy` on the PATH too, next to the fake `codex`."""

    def setUp(self) -> None:
        super().setUp()
        agy = Path(self.environment["PATH"].split(os.pathsep)[0]) / "agy"
        agy.write_text(FAKE_AGY)
        agy.chmod(0o755)
        self.agy_log = self.tmp / "agy-calls.json"
        self.environment["FAKE_AGY_LOG"] = str(self.agy_log)

    def agy_calls(self) -> list[dict]:
        return json.loads(self.agy_log.read_text()) if self.agy_log.exists() else []

    def generate(self, provider: str | None = None, **environment: str) -> Path:
        with mock.patch.dict(os.environ, self.environment | environment):
            return images.generate(
                "Una forbice", [self.reference], "forbici", self.out, provider=provider
            )


class AgyTest(FakeAgyTest):
    """The agy Image Provider, the Antigravity CLI logged in with the user's Google AI
    subscription."""

    providers = '\n[providers]\nimages = "agy"\n'

    def test_agy_draws_the_image_into_out_with_the_reference(self) -> None:
        image = self.generate()
        self.assertEqual(image, self.out / "forbici.png")
        self.assertEqual(image.read_bytes(), b"\x89PNG agy")
        [call] = self.agy_calls()
        self.assertEqual(self.calls(), [])
        # With stdin open agy may wait for an authorization code.
        self.assertTrue(call["stdin_closed"])
        args = call["args"]
        self.assertEqual(args[args.index("--output-format") + 1], "json")
        # agy runs in its sandbox, with its permission checks, like codex in workspace-write.
        self.assertIn("--sandbox", args)
        self.assertNotIn("--dangerously-skip-permissions", args)
        self.assertNotIn("--add-dir", args)
        prompt = args[args.index("-p") + 1]
        self.assertIn("Una forbice", prompt)
        self.assertIn("image.png", prompt)
        # The reference is copied into the folder agy works in, the only one it is given: agy
        # never writes next to the brand pack.
        [copied] = call["files"]
        folder = Path(call["cwd"]).resolve()
        self.assertEqual(Path(copied).name, self.reference.name)
        self.assertIn(Path(copied).resolve().relative_to(folder).as_posix(), prompt)
        self.assertFalse((self.reference.parent / "image.png").exists())

    def test_a_google_api_key_in_the_environment_never_reaches_agy(self) -> None:
        self.generate(GEMINI_API_KEY="AIza-test", GOOGLE_API_KEY="AIza-test")
        [call] = self.agy_calls()
        self.assertEqual(call["api_keys"], [])

    def test_without_agy_it_says_what_is_missing_in_one_line(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate(PATH=str(self.tmp / "vuota"))
        self.assertEqual(
            stop.exception.code,
            "agy is not installed: install the Antigravity CLI, then run agy and log in to the "
            "Google account of your AI subscription",
        )
        self.assertFalse((self.out / "forbici.png").exists())

    def test_a_logged_out_agy_stops_in_one_line_without_waiting(self) -> None:
        started = time.monotonic()
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_AGY_LOGGED_OUT="1")
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual(
            stop.exception.code,
            "agy is not logged in: run agy and log in to the Google account of your AI "
            "subscription",
        )
        self.assertFalse((self.out / "forbici.png").exists())
        # Past its own wait for the login agy answers with this error.
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_AGY_ERROR="authentication failed or timed out")
        self.assertEqual(
            stop.exception.code,
            "agy is not logged in: run agy and log in to the Google account of your AI "
            "subscription",
        )

    def test_an_exhausted_quota_stops_in_one_line(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_AGY_ERROR="RESOURCE_EXHAUSTED: You have exhausted your quota")
        self.assertEqual(
            stop.exception.code,
            "agy: the quota of the Google AI subscription is used up (RESOURCE_EXHAUSTED: You "
            "have exhausted your quota): try again later",
        )
        self.assertFalse((self.out / "forbici.png").exists())

    def test_any_other_error_stops_in_one_line_with_the_answer_of_agy(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_AGY_ERROR="model unavailable")
        self.assertEqual(stop.exception.code, "agy did not draw forbici: model unavailable")

    def test_an_image_never_drawn_stops_in_one_line(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_AGY_NOTHING="1")
        self.assertEqual(stop.exception.code, "agy did not draw forbici: Generated image.png")
        self.assertFalse((self.out / "forbici.png").exists())

    def test_a_drawn_image_is_never_taken_for_a_logged_out_agy(self) -> None:
        image = self.generate(FAKE_AGY_SAY="Done; earlier authentication failed once, retried")
        self.assertEqual(image.read_bytes(), b"\x89PNG agy")

    def test_an_image_that_is_a_link_is_never_read(self) -> None:
        secret = self.tmp / "secret.txt"
        secret.write_text("not an image")
        with self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_AGY_SYMLINK=str(secret))
        self.assertEqual(stop.exception.code, "agy did not draw forbici: Generated image.png")
        self.assertFalse((self.out / "forbici.png").exists())

    def test_past_its_print_timeout_agy_stops_with_the_timeout_line(self) -> None:
        # agy stops at its own --print-timeout, before the wait of reelforge, which has headroom.
        with mock.patch.object(images, "TIMEOUT", 1), self.assertRaises(SystemExit) as stop:
            self.generate(FAKE_AGY_SLEEP="1.5", FAKE_AGY_ERROR="print timeout exceeded")
        self.assertEqual(stop.exception.code, "agy did not finish in 0 minutes: run it again later")
        [call] = self.agy_calls()
        self.assertEqual(call["args"][call["args"].index("--print-timeout") + 1], "1s")

    def test_an_agy_that_never_answers_is_stopped_past_the_headroom(self) -> None:
        started = time.monotonic()
        with (
            mock.patch.object(images, "TIMEOUT", 1),
            mock.patch.object(images, "AGY_HEADROOM", 1),
            self.assertRaises(SystemExit) as stop,
        ):
            self.generate(FAKE_AGY_SLEEP="30")
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual(stop.exception.code, "agy did not finish in 0 minutes: run it again later")


class SeveralImageProvidersTest(FakeAgyTest):
    """providers.images with a list: the first draws, another declared one only when chosen for
    the run, an undeclared one never."""

    providers = '\n[providers]\nimages = ["agy", "codex"]\n'

    def test_the_first_declared_provider_draws_by_default(self) -> None:
        self.assertEqual(self.generate().read_bytes(), b"\x89PNG agy")
        self.assertEqual((len(self.agy_calls()), len(self.calls())), (1, 0))

    def test_another_declared_provider_draws_when_chosen_for_the_run(self) -> None:
        self.assertEqual(self.generate("codex").read_bytes(), b"\x89PNG fake")
        self.assertEqual((len(self.agy_calls()), len(self.calls())), (0, 1))

    def test_an_undeclared_provider_stops_in_one_line_before_spending(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.generate("openai-compatible")
        self.assertEqual(
            stop.exception.code,
            "«openai-compatible» is not an Image Provider of this project: providers.images of "
            "reelforge.toml declares agy, codex",
        )
        self.assertEqual((self.agy_calls(), self.calls()), ([], []))

    def test_a_failing_provider_never_falls_through_to_the_next(self) -> None:
        with self.assertRaises(SystemExit):
            self.generate(FAKE_AGY_ERROR="RESOURCE_EXHAUSTED")
        self.assertEqual(self.calls(), [])


class OneImageProviderTest(FakeAgyTest):
    """A project with one name: the same as before, and only that one may be chosen."""

    def test_codex_draws_and_another_provider_is_undeclared(self) -> None:
        self.assertEqual(self.generate().read_bytes(), b"\x89PNG fake")
        with self.assertRaises(SystemExit) as stop:
            self.generate("agy")
        self.assertEqual(
            stop.exception.code,
            "«agy» is not an Image Provider of this project: providers.images of reelforge.toml "
            "declares codex",
        )
        self.assertEqual(self.agy_calls(), [])
