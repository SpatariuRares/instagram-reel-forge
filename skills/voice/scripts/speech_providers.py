"""The two fixed providers of the voice: ElevenLabs makes it (`speech`), Whisper checks it
(`transcribe`). The keys come from the environment, or from the local environment files of the
project (`.env.local`, `.env`, in its root and in the main checkout of its git repository); their
value is never printed, and every message names only the variable."""

import json
import os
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


class Unavailable(Exception):
    """Whisper does not answer (no URL, no key, an error or a timeout): the check is skipped, and
    the audio already paid to ElevenLabs is not lost."""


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


def speech(voice: Voice, text: str, seed: int) -> bytes:
    """The MP3 of one block of the script; the tags in brackets are left to the model, which
    performs them and does not read them aloud."""
    key = secret(voice.key_env, voice.root)
    if not key:
        raise SystemExit(
            f"{voice.key_env} is missing from the environment and from the .env files of "
            f"{voice.root}"
        )
    req = urllib.request.Request(
        f"{ELEVENLABS}/v1/text-to-speech/{voice.voice_id}?output_format={voice.output_format}",
        data=json.dumps(
            {"text": text, "model_id": voice.model, "language_code": voice.language, "seed": seed}
        ).encode(),
        method="POST",
        headers={"xi-api-key": key, "Content-Type": "application/json"},
    )
    for attempt in range(len(WAITS) + 1):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            problem = f"HTTP {e.code} {e.read()[:600].decode(errors='replace')}"
            if e.code not in RETRY_STATUS:
                raise SystemExit(f"ElevenLabs: {problem}") from None
        except urllib.error.URLError as e:
            problem = f"unreachable ({e.reason})"
        except TimeoutError:
            problem = "no answer in 180 s"
        if attempt < len(WAITS):
            print(f"ElevenLabs: {problem}, retrying in {WAITS[attempt]} s")
            time.sleep(WAITS[attempt])
    raise SystemExit(f"ElevenLabs: {problem}, after {len(WAITS) + 1} attempts")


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
