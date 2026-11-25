"""The providers of the voice: the project's Speech Provider makes it (`speech`, with its adapter
in SPEECH_ADAPTERS), its Transcription Provider checks it (`transcribe`, with its adapter in
TRANSCRIPTION_ADAPTERS). The keys come from the environment, or from the local environment files
of the project (`.env.local`, `.env`, in its root and in the main checkout of its git
repository); their value is never printed, and every message names only the variable."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    # Only for the annotations: speech_settings reads the adapters of this module.
    from speech_settings import Voice

ELEVENLABS = "https://api.elevenlabs.io"
# Rate limits and server errors are retried, with growing waits; the rest are not.
RETRY_STATUS = {429, 500, 502, 503, 504}
WAITS = (2, 8)
TAG = re.compile(r"\[[^\]]*\]")


class Unavailable(Exception):
    """The Transcription Provider does not answer (no url, no key, an error or a timeout): the
    check is skipped, and the audio already paid to the Speech Provider is not lost. The message
    names the provider."""


def spoken(text: str) -> str:
    """The text that is said, without the tags in brackets: what the Transcription Provider must
    hear, and what a model that does not perform the tags gets."""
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


@dataclass(frozen=True, kw_only=True)
class SpeechAdapter(ABC):
    """The adapter of one Speech Provider: the settings of the section of its name in the voice
    file, and the request for one block of the script. Every adapter has a Speech Model, which
    picks the Script Guide, and the variable with its key, if it wants one. The `what` of the
    metadata of each setting says what it is, for the line that says it is missing or wrong."""

    name: ClassVar[str]  # the name of the provider, and of its section
    model: str = field(metadata={"what": "the Speech Model"})
    key_env: str | None = field(
        default=None, metadata={"what": "the name of the variable with the key"}
    )

    @abstractmethod
    def request(
        self, text: str, seed: int, language: str, key: str | None
    ) -> urllib.request.Request:
        """The request for one block of the script, with the key of the provider (None if its
        settings name no variable)."""


@dataclass(frozen=True, kw_only=True)
class ElevenLabs(SpeechAdapter):
    """The voice at ElevenLabs (`POST /v1/text-to-speech/{voice_id}`)."""

    name: ClassVar[str] = "elevenlabs"
    voice_id: str = field(
        metadata={"what": "the id of the voice at ElevenLabs (My Voices, or the API)"}
    )
    model: str = field(
        default="eleven_v3",
        metadata={"what": "the Speech Model at ElevenLabs (eleven_v3 performs the [tags])"},
    )
    output_format: str = field(
        default="mp3_44100_128",
        metadata={"what": "the audio format at ElevenLabs (mp3_44100_128 on the free plan)"},
    )
    key_env: str = field(
        default="ELEVENLABS_API_KEY",
        metadata={"what": "the name of the variable with the ElevenLabs key"},
    )

    def request(
        self, text: str, seed: int, language: str, key: str | None
    ) -> urllib.request.Request:
        """`POST /v1/text-to-speech/{voice_id}`: the seed picks a take."""
        return urllib.request.Request(
            f"{ELEVENLABS}/v1/text-to-speech/{self.voice_id}?output_format={self.output_format}",
            data=json.dumps(
                {"text": text, "model_id": self.model, "language_code": language, "seed": seed}
            ).encode(),
            method="POST",
            headers={"xi-api-key": key, "Content-Type": "application/json"},
        )


@dataclass(frozen=True, kw_only=True)
class OpenAICompatible(SpeechAdapter):
    """The voice behind an OpenAI-compatible speech API (`POST <url>/v1/audio/speech`)."""

    name: ClassVar[str] = "openai-compatible"
    url: str = field(metadata={"what": "the address of the server, without /v1"})
    voice: str = field(metadata={"what": "the name of the voice on the server"})
    model: str = field(metadata={"what": "the Speech Model of the server"})
    key_env: str | None = field(
        default=None,
        metadata={"what": "the name of the variable with its bearer key, if it wants one"},
    )

    def request(
        self, text: str, seed: int, language: str, key: str | None
    ) -> urllib.request.Request:
        """`POST <url>/v1/audio/speech`, with a bearer key only if the settings name one. The API
        has no seed: every attempt is a new take, and the seed only names its file."""
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        body = {"model": self.model, "voice": self.voice, "input": text, "response_format": "mp3"}
        return urllib.request.Request(
            self.url.rstrip("/") + "/v1/audio/speech",
            data=json.dumps(body).encode(),
            method="POST",
            headers=headers,
        )


# The adapter of each Speech Provider, by its name: the section of its settings in the voice file.
SPEECH_ADAPTERS = {adapter.name: adapter for adapter in (ElevenLabs, OpenAICompatible)}


def speech(voice: Voice, text: str, seed: int) -> bytes:
    """The MP3 of one block of the script, from the Speech Provider of the project. The tags in
    brackets go to the model only if its Script Guide says it performs them; otherwise they are
    taken out, never read aloud. Rate limits and server errors are retried."""
    if not voice.guide.performed:
        text = spoken(text)
    req = voice.speech.request(text, seed, voice.language, _key(voice))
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


@dataclass(frozen=True, kw_only=True)
class TranscriptionAdapter(ABC):
    """The adapter of one Transcription Provider: the settings of `[check.<its name>]` in the
    voice file, and the request that sends it one take. Every adapter has the address of its
    server, without which the check is skipped, and the variable with its key, if it wants one.
    The `what` of the metadata of each setting says what it is, as for the Speech Providers."""

    name: ClassVar[str]  # the name of the provider, and of its section under [check]
    endpoint: ClassVar[str]  # the path of its API, which the messages name with the provider
    url: str = field(metadata={"what": "the address of the server, without /v1"})
    key_env: str | None = field(
        default=None,
        metadata={"what": "the name of the variable with its bearer key, if it wants one"},
    )

    @abstractmethod
    def request(self, audio: Path, language: str, key: str | None) -> urllib.request.Request:
        """The request for one take, with the key of the provider (None if its settings name no
        variable)."""

    @abstractmethod
    def text(self, answer: bytes) -> str:
        """What the provider heard, as plain text, from its answer."""


@dataclass(frozen=True, kw_only=True)
class OpenAICompatibleTranscription(TranscriptionAdapter):
    """A server with an OpenAI-compatible transcription API (`POST <url>/v1/audio/transcriptions`),
    for example a Whisper server."""

    name: ClassVar[str] = "openai-compatible"
    endpoint: ClassVar[str] = "/v1/audio/transcriptions"
    model: str = field(default="small", metadata={"what": "the transcription model of the server"})

    def request(self, audio: Path, language: str, key: str | None) -> urllib.request.Request:
        """A multipart form with the take, the model and the language; a bearer key only if the
        settings name one."""
        headers = {}
        if key:
            headers["Authorization"] = "Bearer " + key
        body, headers["Content-Type"] = _multipart(
            {"model": self.model, "language": language, "response_format": "json"}, audio
        )
        return urllib.request.Request(
            self.url.rstrip("/") + self.endpoint, data=body, method="POST", headers=headers
        )

    def text(self, answer: bytes) -> str:
        return json.loads(answer).get("text", "").strip()


# The adapter of each Transcription Provider, by its name: `[check.<name>]` in the voice file.
TRANSCRIPTION_ADAPTERS = {adapter.name: adapter for adapter in (OpenAICompatibleTranscription,)}


def transcribe(voice: Voice, audio: Path, timeout: int = 900) -> str:
    """What the Transcription Provider of the project hears in the audio, as plain text."""
    check = voice.check
    adapter = check.transcription
    if adapter is None:
        raise Unavailable(f"{check.provider}: no url in [check.{check.provider}] of {voice.file}")
    where = f"{adapter.name} {adapter.endpoint}"
    key = None
    if adapter.key_env:
        key = secret(adapter.key_env, voice.root)
        if not key:
            raise Unavailable(
                f"{where}: {adapter.key_env} is missing from the environment and .env files"
            )
    req = adapter.request(audio, voice.language, key)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return adapter.text(r.read())
    except urllib.error.HTTPError as e:
        raise Unavailable(
            f"{where}: HTTP {e.code} {e.read()[:600].decode(errors='replace')}"
        ) from None
    except urllib.error.URLError as e:
        raise Unavailable(f"{where}: unreachable ({e.reason})") from None
    except TimeoutError:
        raise Unavailable(f"{where}: no answer in {timeout} s") from None
