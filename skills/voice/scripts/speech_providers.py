"""The providers of the voice: the project's Speech Provider makes it (`speech`, one adapter per
provider in ADAPTERS), Whisper checks it (`transcribe`). The keys come from the environment, or
from the local environment files of the project (`.env.local`, `.env`, in its root and in the
main checkout of its git repository); their value is never printed, and every message names only
the variable."""

import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from speech_settings import Voice

ELEVENLABS = "https://api.elevenlabs.io"
# Rate limits and server errors are retried, with growing waits; the rest are not.
RETRY_STATUS = {429, 500, 502, 503, 504}
WAITS = (2, 8)
TAG = re.compile(r"\[[^\]]*\]")


class Unavailable(Exception):
    """Whisper does not answer (no URL, no key, an error or a timeout): the check is skipped, and
    the audio already paid to the Speech Provider is not lost."""


def spoken(text: str) -> str:
    """The text that is said, without the tags in brackets: what Whisper must hear, and what a
    model that does not perform the tags gets."""
    return " ".join(TAG.sub(" ", text).split())


def _env_folders(root: Path) -> list[Path]:
    """The project root and the main checkout of its repository (also from a worktree)."""
    folders = [root]
    done = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode == 0 and done.stdout.strip():
        main = Path(done.stdout.strip()).parent
        if main not in folders:
            folders.append(main)
    return folders


def secret(name: str, root: Path) -> str | None:
    """The value of the variable `name`, or None if it is nowhere."""
    if value := os.environ.get(name):
        return value
    for folder in _env_folders(root):
        for file in (".env.local", ".env"):
            env = folder / file
            if not env.is_file():
                continue
            for line in env.read_text().splitlines():
                if line.startswith(name + "="):
                    if value := line.split("=", 1)[1].strip().strip("\"'"):
                        return value
    return None


def _key(voice: Voice) -> str | None:
    """The key of the Speech Provider, None if its settings name no variable."""
    name = voice.speech.key_env
    if name is None:
        return None
    if key := secret(name, voice.root):
        return key
    raise SystemExit(
        f"{name} is missing from the environment and from the .env files of {voice.root}"
    )


def _elevenlabs(voice: Voice, text: str, seed: int) -> urllib.request.Request:
    """`POST /v1/text-to-speech/{voice_id}`: the model performs the tags, the seed picks a take."""
    settings = voice.speech
    return urllib.request.Request(
        f"{ELEVENLABS}/v1/text-to-speech/{settings.voice_id}"
        f"?output_format={settings.output_format}",
        data=json.dumps(
            {
                "text": text,
                "model_id": settings.model,
                "language_code": voice.language,
                "seed": seed,
            }
        ).encode(),
        method="POST",
        headers={"xi-api-key": _key(voice), "Content-Type": "application/json"},
    )


def _openai_compatible(voice: Voice, text: str, seed: int) -> urllib.request.Request:
    """`POST <url>/v1/audio/speech`, with a bearer key only if the settings name one. The API has
    no seed: every attempt is a new take, and the seed only names its file."""
    settings = voice.speech
    headers = {"Content-Type": "application/json"}
    if key := _key(voice):
        headers["Authorization"] = "Bearer " + key
    body = {
        "model": settings.model,
        "voice": settings.voice,
        "input": text,
        "response_format": "mp3",
    }
    return urllib.request.Request(
        settings.url.rstrip("/") + "/v1/audio/speech",
        data=json.dumps(body).encode(),
        method="POST",
        headers=headers,
    )


# The request of each Speech Provider for one block of the script, by its name.
ADAPTERS = {"elevenlabs": _elevenlabs, "openai-compatible": _openai_compatible}


def speech(voice: Voice, text: str, seed: int) -> bytes:
    """The MP3 of one block of the script, from the Speech Provider of the project. The tags in
    brackets go to the model only if its Script Guide says it performs them; otherwise they are
    taken out, never read aloud. Rate limits and server errors are retried."""
    if not voice.guide.performed:
        text = spoken(text)
    req = ADAPTERS[voice.provider](voice, text, seed)
    for attempt in range(len(WAITS) + 1):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            problem = f"HTTP {e.code} {e.read()[:600].decode(errors='replace')}"
            if e.code not in RETRY_STATUS:
                raise SystemExit(f"{voice.provider}: {problem}") from None
        except urllib.error.URLError as e:
            problem = f"unreachable ({e.reason})"
        except TimeoutError:
            problem = "no answer in 180 s"
        if attempt < len(WAITS):
            print(f"{voice.provider}: {problem}, retrying in {WAITS[attempt]} s")
            time.sleep(WAITS[attempt])
    raise SystemExit(f"{voice.provider}: {problem}, after {len(WAITS) + 1} attempts")


def _multipart(fields: dict[str, str], file: Path) -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    body = b"".join(
        f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    )
    body += (
        (
            f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
        + file.read_bytes()
        + f"\r\n--{b}--\r\n".encode()
    )
    return body, f"multipart/form-data; boundary={b}"


def transcribe(voice: Voice, audio: Path, timeout: int = 900) -> str:
    """What Whisper hears in the audio, as plain text."""
    check = voice.check
    if not check.url:
        raise Unavailable(f"no check.url in {voice.file}")
    headers = {}
    if check.key_env:
        key = secret(check.key_env, voice.root)
        if not key:
            raise Unavailable(f"{check.key_env} is missing from the environment and .env files")
        headers["Authorization"] = "Bearer " + key
    body, headers["Content-Type"] = _multipart(
        {"model": check.model, "language": voice.language, "response_format": "json"}, audio
    )
    path = "/v1/audio/transcriptions"
    req = urllib.request.Request(
        check.url.rstrip("/") + path, data=body, method="POST", headers=headers
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()).get("text", "").strip()
    except urllib.error.HTTPError as e:
        raise Unavailable(
            f"Whisper {path}: HTTP {e.code} {e.read()[:600].decode(errors='replace')}"
        ) from None
    except urllib.error.URLError as e:
        raise Unavailable(str(e.reason)) from None
    except TimeoutError:
        raise Unavailable(f"Whisper {path}: no answer in {timeout} s") from None
