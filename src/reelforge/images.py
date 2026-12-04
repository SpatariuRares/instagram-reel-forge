"""The images of the page (the presenter sheets, the illustrations of the explainers, the memes)
generated with the project's Image Provider, `providers.images` of reelforge.toml, through its
adapter in ADAPTERS: `codex` (the default), logged in with the user's ChatGPT account, no paid
API; `agy`, the Antigravity CLI logged in with the user's Google AI subscription, no paid API
either; or `openai-compatible`, a server with the OpenAI images API and the settings of
[images.openai-compatible]. Its key is read from the environment or from the .env files of the
project root and of the main checkout of its git repository (so it works from a worktree), and
is never printed. `providers.images` may declare several, in order of preference: the first
draws, another declared one only when a command chooses it for its run, and none falls through
to another. The only module that runs `codex` or `agy` or calls an image API."""

import base64
import http.client
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from . import brand, config

# The kinds of image, by their command-line name, and the drafts folder of each one inside the
# brand pack. The folder names are those of the first release, kept so existing brand packs work;
# the old command-line names (the folder names) still work as aliases.
SHEETS, MEMES, ILLUSTRATIONS = "fogli", "meme", "illustrazioni"
FOLDERS = {"sheets": SHEETS, "memes": MEMES, "illustrations": ILLUSTRATIONS}
KINDS = (*FOLDERS, *FOLDERS.values())
# The drafts folder of the images, in the presenter folder or in the brand pack.
DRAFTS = "bozze"
# The character sheet of an outfit, whose drawing style the illustrations copy.
SHEET = "foglio.webp"
# An image takes about a minute and a half: past ten, the Image Provider is stuck.
TIMEOUT = 600
# How much longer than its own --print-timeout agy is waited for, before it is stopped.
AGY_HEADROOM = 60
# The file Codex copies into its working folder, one per image.
DRAWN = "image.png"
# The file name in the folder of its kind, checked before spending the quota.
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
# The keys `codex exec` would use instead of the ChatGPT login, paying for each image.
API_KEYS = ("OPENAI_API_KEY", "CODEX_API_KEY")
LOGGED_IN = "Logged in using ChatGPT"
# The keys agy could use instead of the Google login, paying for each image.
GOOGLE_API_KEYS = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
# What a logged-out agy writes on stderr before it waits for a login in the browser.
AGY_LOGIN = "Authentication required"
# The error of agy -p --output-format json when it has no login.
AGY_LOGGED_OUT = "authentication failed"
# The words of an agy error about a used-up quota.
QUOTA = re.compile(r"quota|RESOURCE_EXHAUSTED|rate.?limit|usage limit|\b429\b", re.IGNORECASE)
# The style of the illustrations: the line of the presenter (her sheet is attached only for
# that), no people, no lettering or brands, and the white background of the card that holds
# them. A drawing is an asset of the library, not of a single post: it shows the idea, and the
# card carries the text of the post.
ILLUSTRATION_STYLE = (
    "The attached image is ONLY a reference for the drawing style: modern flat 2D illustration, "
    "bold clean black outlines, simple cel shading with at most one shadow tone, crisp vector "
    "look. Do NOT draw the character from the reference, and draw no people at all. No text, no "
    "letters, no numbers, no logos, no brand marks. Square image, one centered illustration with "
    "generous empty margin around it, on a plain pure white background. Do not use lime or "
    "yellow-green. It is a reusable stock asset: draw the general idea, with no detail tied to "
    "one specific date, event or post.\n\nSUBJECT: "
)


def folder_of(kind: str) -> str:
    """The drafts folder of a kind of image, by its English or its older name."""
    return FOLDERS.get(kind, kind)


def drafts() -> Path:
    """Where the images go: only drafts, one folder per kind, never directly among the assets,
    the poses or the content, where they are copied only after approval. The other folders of the
    drafts (references, prompts) are filled by whoever works by hand. It is in the presenter
    folder of the brand pack or, without, in the brand pack; read when needed, not on import."""
    pack = brand.current()
    return (pack.presenter.folder if pack.presenter else pack.folder) / DRAFTS


def illustration(
    name: str, subject: str, out: Path | None = None, provider: str | None = None
) -> Path:
    """The illustration of a slide of the explainer, in the style of the presenter (her sheet),
    among the illustration drafts without `out`, drawn by `provider` (generate). The background
    comes out almost white (#FDFDFD): brought to the white of the card, its frame does not
    show."""
    presenter = brand.current().presenter
    if presenter is None:
        sys.exit(
            "the illustrations take their style from the presenter sheet: "
            "the brand pack has no presenter"
        )
    style = [presenter.folder / presenter.base_outfit / SHEET]
    out = drafts() / ILLUSTRATIONS if out is None else out
    image = generate(ILLUSTRATION_STYLE + subject, style, name, out, provider=provider)
    try:
        subprocess.run(
            ["magick", str(image), "-fuzz", "2%", "-fill", "white", "-opaque", "white", str(image)],
            check=True,
        )
    except FileNotFoundError, subprocess.CalledProcessError:
        sys.exit(f"{image}: generated, but the background stays almost white (ImageMagick 7?)")
    return image


def generate(
    prompt: str, references: Sequence[Path], name: str, out: Path, provider: str | None = None
) -> Path:
    """An image from the `prompt` with the reference images, in `out/<name>.png`, drawn by the
    project's Image Provider: `provider` if given, one declared in providers.images, else the
    first declared. Stops with one line, writing nothing, if the provider is not declared or
    cannot draw it: never another provider in its place."""
    if not NAME.fullmatch(name):
        sys.exit(f"«{name}»: the name is lowercase, with digits and dashes (scissors, eu-inc-1)")
    project = config.project()
    chosen = project.providers["images"] if provider is None else provider
    if chosen not in project.image_providers:
        sys.exit(
            f"«{chosen}» is not an Image Provider of this project: providers.images of "
            f"{config.FILE} declares {', '.join(project.image_providers)}"
        )
    adapter, settings = ADAPTERS[chosen], project.image_settings_of.get(chosen)
    drawer = adapter() if settings is None else adapter(settings, project.root)
    image = drawer.draw(prompt, references, name)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{name}.png"
    target.write_bytes(image)
    return target


class Adapter(ABC):
    """An Image Provider: its name, the one of `providers.images`, its `schema`, the dataclass of
    its settings in [images.<name>] (None without), and how it draws one image. A provider with
    settings is made with them and the project root, where the .env files of its key are; one
    without, with nothing."""

    name: ClassVar[str]
    schema: ClassVar[type | None] = None

    @abstractmethod
    def draw(self, prompt: str, references: Sequence[Path], name: str) -> bytes:
        """The PNG of the image `name`; stops with one line if it cannot be drawn."""


class Codex(Adapter):
    """Codex, logged in with the user's ChatGPT account: no paid API."""

    name = "codex"

    def draw(self, prompt: str, references: Sequence[Path], name: str) -> bytes:
        """Stops if Codex is missing, if it is not logged in to ChatGPT (an API key would spend)
        or if it draws nothing."""
        _check_login()
        with tempfile.TemporaryDirectory() as tmp:
            request = _request(prompt, f"copy it into the current directory as {DRAWN}")
            command = ["codex", "exec", "--skip-git-repo-check", "-s", "workspace-write", "-C", tmp]
            command += [request, *(a for reference in references for a in ("-i", str(reference)))]
            try:
                # With stdin open `codex exec` waits for more input, and in the background never
                # starts.
                done = subprocess.run(
                    command,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=TIMEOUT,
                    check=False,
                    # Without the API keys Codex can only use the ChatGPT login.
                    env=_without(API_KEYS),
                )
            except subprocess.TimeoutExpired:
                sys.exit(_late("Codex"))
            if (image := _drawn(Path(tmp))) is None:
                answer = "\n".join((done.stdout + done.stderr).strip().splitlines()[-5:])
                sys.exit(_not_drawn("Codex", name, "\n" + answer))
            return image


class Agy(Adapter):
    """agy, the Antigravity CLI, logged in with the user's Google AI subscription: no paid API.
    It runs `agy -p --sandbox` (print mode in its sandbox, with its permission checks, JSON
    answer) in an empty folder with copies of the reference images, the only folder it is given,
    and asks agy's built-in image tool to save the image there."""

    name = "agy"

    def draw(self, prompt: str, references: Sequence[Path], name: str) -> bytes:
        """Stops if agy is missing, if it is not logged in (it would wait for a login in the
        browser), if the quota of the subscription is used up, if it does not finish in TIMEOUT
        seconds or if it draws nothing."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            copies = []
            for number, reference in enumerate(references, 1):
                copy = folder / "references" / str(number) / reference.name
                copy.parent.mkdir(parents=True)
                copy.write_bytes(reference.read_bytes())
                copies.append(copy.relative_to(folder).as_posix())
            given = f"Use these reference images: {', '.join(copies)}.\n\n" if copies else ""
            request = _request(
                given + prompt, f"save it as a PNG into the current directory as {DRAWN}"
            )
            command = ["agy", "-p", request, "--output-format", "json"]
            command += ["--sandbox", "--print-timeout", f"{TIMEOUT}s"]
            answer, logged_out, late = _run_agy(command, folder)
            # A drawn image wins over any word of the answer.
            if (image := _drawn(folder)) is not None:
                return image
        if logged_out or AGY_LOGGED_OUT in answer:
            sys.exit(
                "agy is not logged in: run agy and log in to the Google account of your AI "
                "subscription"
            )
        if late:
            sys.exit(_late("agy"))
        try:
            said = json.loads(answer)
            error = said.get("error") or said.get("response") or ""
        except ValueError, AttributeError:
            error = answer
        error = " ".join(str(error).split())
        if QUOTA.search(error):
            sys.exit(
                f"agy: the quota of the Google AI subscription is used up ({error}): try again "
                "later"
            )
        sys.exit(_not_drawn("agy", name, " " + error))


def _request(prompt: str, save: str) -> str:
    """What Codex and agy are asked: one image from `prompt` with their built-in image tool,
    then `save` (where the image goes)."""
    return (
        "Use your built-in image generation tool to create ONE image. Do not write code and do "
        f"not call any API.\n\n{prompt}\n\nWhen the image is generated, {save}."
    )


def _without(keys: Sequence[str]) -> dict[str, str]:
    """The environment without the API `keys`: the CLI can only use the subscription login,
    never a key that pays for each image."""
    return {key: value for key, value in os.environ.items() if key not in keys}


def _drawn(folder: Path) -> bytes | None:
    """The image saved in `folder` as DRAWN; None if there is none, or if it is a link, which
    could point at any file of the user."""
    drawn = folder / DRAWN
    if drawn.is_symlink() or not drawn.is_file():
        return None
    return drawn.read_bytes()


def _late(who: str) -> str:
    """The line of a provider that did not finish in TIMEOUT seconds."""
    return f"{who} did not finish in {TIMEOUT // 60} minutes: run it again later"


def _not_drawn(who: str, name: str, answer: str) -> str:
    """The line of a provider that drew no image `name`, followed by its `answer`."""
    return f"{who} did not draw {name}:{answer}"


def _run_agy(command: list[str], folder: Path) -> tuple[str, bool, bool]:
    """The answer of `command` run in `folder`, whether agy asked for a login (then it is
    stopped at once, instead of waiting for a browser no one opens) and whether it ran out of
    time: past its own --print-timeout of TIMEOUT seconds, or stopped by this wait, which
    gives it AGY_HEADROOM seconds more. Stops with one line if agy is missing."""
    started = time.monotonic()
    try:
        # With stdin open agy waits for an authorization code to be pasted.
        running = subprocess.Popen(
            command,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            # Without the API keys agy can only use the Google login.
            env=_without(GOOGLE_API_KEYS),
        )
    except FileNotFoundError:
        sys.exit(
            "agy is not installed: install the Antigravity CLI, then run agy and log in to the "
            "Google account of your AI subscription"
        )
    logged_out = threading.Event()
    answer: list[str] = []

    def watch() -> None:
        for line in running.stderr:
            if AGY_LOGIN in line:
                logged_out.set()
                running.kill()

    readers = [
        threading.Thread(target=watch, daemon=True),
        threading.Thread(target=lambda: answer.append(running.stdout.read()), daemon=True),
    ]
    for reader in readers:
        reader.start()
    try:
        running.wait(timeout=TIMEOUT + AGY_HEADROOM)
    except subprocess.TimeoutExpired:
        running.kill()
        running.wait()
    for reader in readers:
        reader.join(timeout=5)
    late = not logged_out.is_set() and time.monotonic() - started >= TIMEOUT
    return "".join(answer), logged_out.is_set(), late


@dataclass(frozen=True)
class OpenAICompatible(Adapter):
    """A server with the OpenAI images API: an edit of the reference images
    (`POST <url>/v1/images/edits`, multipart), or without them a new image
    (`POST <url>/v1/images/generations`, JSON), with the settings of [images.openai-compatible]
    and its key from the .env files of the project `root`."""

    name: ClassVar[str] = "openai-compatible"
    schema: ClassVar[type | None] = config.ImageSettings
    edits: ClassVar[str] = "/v1/images/edits"  # the path of the edits API
    generations: ClassVar[str] = "/v1/images/generations"  # the path of the generations API
    settings: config.ImageSettings
    root: Path

    def where(self, endpoint: str) -> str:
        """The provider and the path of its API, at the start of every message about a request."""
        return f"{self.name} {endpoint}"

    def draw(self, prompt: str, references: Sequence[Path], name: str) -> bytes:
        """Asks for no answer format, which the gpt-image models refuse: the image comes back in
        base64 (`b64_json`, always with gpt-image) or as a link (`url`, the default of dall-e),
        downloaded without the key. Stops if the key is nowhere, if the server or the link
        answers with an error, or if the answer has no image."""
        settings = self.settings
        endpoint = self.edits if references else self.generations
        where = self.where(endpoint)
        key = secret(settings.key_env, self.root)
        if key is None:
            sys.exit(
                f"{where}: {settings.key_env} is missing from the environment and from the .env "
                f"files of {self.root}"
            )
        fields = {"model": settings.model, "prompt": prompt, "n": 1}
        if settings.size:
            fields["size"] = settings.size
        if references:
            body, kind = _multipart(fields, references)
        else:
            body, kind = json.dumps(fields).encode(), "application/json"
        request = urllib.request.Request(
            settings.url.rstrip("/") + endpoint,
            data=body,
            method="POST",
            headers={"Authorization": "Bearer " + key, "Content-Type": kind},
        )
        answer = _answer(request, where)
        try:
            image = json.loads(answer)["data"][0]
            if image.get("b64_json"):
                return base64.b64decode(image["b64_json"], validate=True)
            link = image["url"]
            if not link.startswith(("https://", "http://")):
                raise ValueError(link)
        except ValueError, KeyError, IndexError, TypeError, AttributeError:
            sys.exit(f"{where}: no image in the answer")
        # The link is not the API of the provider: it gets no key.
        return _answer(urllib.request.Request(link), where)


# The registry of the Image Providers (registry.py): the adapter of each, by its name in
# `providers.images`, the default first.
ADAPTERS = {adapter.name: adapter for adapter in (Codex, OpenAICompatible, Agy)}


def secret(name: str, root: Path) -> str | None:
    """The value of the variable `name`: from the environment, else from `.env.local` or `.env`
    in the project root, then in the main checkout of its git repository; None if it is
    nowhere."""
    if value := os.environ.get(name):
        return value
    for folder in _env_folders(root):
        for file in (folder / ".env.local", folder / ".env"):
            if not file.is_file():
                continue
            for line in file.read_text().splitlines():
                if line.startswith(name + "=") and (
                    value := line.split("=", 1)[1].strip().strip("\"'")
                ):
                    return value
    return None


def _env_folders(root: Path) -> list[Path]:
    """The project root and the main checkout of its git repository (also from a worktree)."""
    folders = [root]
    done = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode == 0 and done.stdout.strip():
        main = Path(done.stdout.strip()).parent
        if main not in folders:
            folders.append(main)
    return folders


def _multipart(fields: dict[str, object], references: Sequence[Path]) -> tuple[bytes, str]:
    """A multipart form with the fields and one `image[]` part per reference image, with the
    content type of the form."""
    boundary = uuid.uuid4().hex
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        for key, value in fields.items()
    )
    for reference in references:
        kind = mimetypes.guess_type(reference.name)[0] or "application/octet-stream"
        body += (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; '
                f'filename="{reference.name}"\r\nContent-Type: {kind}\r\n\r\n'
            ).encode()
            + reference.read_bytes()
            + b"\r\n"
        )
    return body + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def _answer(request: urllib.request.Request, where: str) -> bytes:
    """The answer of the provider; stops with one line, starting with `where`, if it answers with
    an error, cannot be reached, does not answer in TIMEOUT seconds or drops the connection."""
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
            return answer.read()
    except urllib.error.HTTPError as error:
        with error:
            start = " ".join(error.read()[:300].decode(errors="replace").split())
        sys.exit(f"{where}: HTTP {error.code} {start}")
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError):
            sys.exit(f"{where}: no answer in {TIMEOUT} s")
        sys.exit(f"{where}: unreachable ({error.reason})")
    except TimeoutError:
        sys.exit(f"{where}: no answer in {TIMEOUT} s")
    except (OSError, http.client.HTTPException) as error:
        # The connection dropped before the answer or while its body was read.
        sys.exit(f"{where}: connection lost ({error})")


def _check_login() -> None:
    """Codex logged in to the ChatGPT account: with an API key each image would be paid for."""
    try:
        status = subprocess.run(
            ["codex", "login", "status"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except FileNotFoundError:
        sys.exit("Codex is not installed: npm install -g @openai/codex, then codex login")
    except subprocess.TimeoutExpired:
        sys.exit("codex login status does not answer: check Codex and run it again")
    if status.returncode != 0 or LOGGED_IN not in status.stdout + status.stderr:
        sys.exit("Codex is not logged in to a ChatGPT account: run codex login and pick ChatGPT")
