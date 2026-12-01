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


class Adapter(ABC):
    """What the adapters of both kinds of provider have: the name of the provider, the path of
    its API, which every message names with the provider (`where`), and the variable with its
    key, if it wants one. Each kind declares its settings as the fields of a dataclass."""

    name: ClassVar[str]  # the name of the provider, and of its section
    endpoint: ClassVar[str]  # the path of its API
    key_env: str | None

    @property
    def where(self) -> str:
        """The provider and its API, at the start of every message about it."""
        return f"{self.name} {self.endpoint}"


class Failed(Exception):
    """A provider did not answer a request: the problem in words, and its HTTP status if it
    answered with an error."""

    def __init__(self, problem: str, status: int | None = None) -> None:
        super().__init__(problem)
        self.status = status


def _key(adapter: Adapter, root: Path, error: type[Exception]) -> str | None:
    """The key of a provider, None if its settings name no variable. Without its value, `error`
    says so: SystemExit stops the Speech Provider, Unavailable skips the check."""
    if adapter.key_env is None:
        return None
    if key := secret(adapter.key_env, root):
        return key
    raise error(
        f"{adapter.where}: {adapter.key_env} is missing from the environment and from the .env "
        f"files of {root}"
    )


def _answer(req: urllib.request.Request, timeout: int) -> bytes:
    """The answer of a provider to a request; Failed if it answers with an error, cannot be
    reached or does not answer in `timeout` seconds."""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise Failed(f"HTTP {e.code} {e.read()[:600].decode(errors='replace')}", e.code) from None
    except urllib.error.URLError as e:
        raise Failed(f"unreachable ({e.reason})") from None
    except TimeoutError:
        raise Failed(f"no answer in {timeout} s") from None


@dataclass(frozen=True, kw_only=True)
class SpeechAdapter(Adapter):
    """The adapter of one Speech Provider: the settings of the section of its name in the voice
    file, and the request for one block of the script. Every adapter has a Speech Model, which
    picks the Script Guide, and the variable with its key, if it wants one. The `what` of the
    metadata of each setting says what it is, for the line that says it is missing or wrong."""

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
    endpoint: ClassVar[str] = "/v1/text-to-speech"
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
            f"{ELEVENLABS}{self.endpoint}/{self.voice_id}?output_format={self.output_format}",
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
    endpoint: ClassVar[str] = "/v1/audio/speech"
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
            self.url.rstrip("/") + self.endpoint,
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
    adapter = voice.speech
    req = adapter.request(text, seed, voice.language, _key(adapter, voice.root, SystemExit))
    for attempt in range(len(WAITS) + 1):
        try:
            return _answer(req, 180)
        except Failed as failed:
            problem = f"{adapter.where}: {failed}"
            if failed.status is not None and failed.status not in RETRY_STATUS:
                raise SystemExit(problem) from None
        if attempt < len(WAITS):
            print(f"{problem}, retrying in {WAITS[attempt]} s")
            time.sleep(WAITS[attempt])
    raise SystemExit(f"{problem}, after {len(WAITS) + 1} attempts")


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
class TranscriptionAdapter(Adapter):
    """The adapter of one Transcription Provider: the settings of `[check.<its name>]` in the
    voice file, and the request that sends it one take. Every adapter has the address of its
    server, without which the check is skipped, and the variable with its key, if it wants one;
    its other settings have a default, for a check that is skipped. The `what` of the metadata
    of each setting says what it is, as for the Speech Providers."""

    url: str | None = field(
        default=None,
        metadata={"what": "the address of the server, without /v1; without it, no check"},
    )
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

    def words_request(
        self, audio: Path, language: str, key: str | None
    ) -> urllib.request.Request | None:
        """The request for the word timings of the whole voice; None if the provider cannot time
        words (the default)."""
        return None

    def words(self, answer: bytes) -> list[dict] | None:
        """The timed words of its answer, each {"word", "start", "end"} in seconds; None if the
        answer has none."""
        return None


@dataclass(frozen=True, kw_only=True)
class OpenAICompatibleTranscription(TranscriptionAdapter):
    """A server with an OpenAI-compatible transcription API (`POST <url>/v1/audio/transcriptions`),
    for example a server running Whisper."""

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

    def words_request(
        self, audio: Path, language: str, key: str | None
    ) -> urllib.request.Request | None:
        """The same form asking for `verbose_json` with word timestamps."""
        headers = {}
        if key:
            headers["Authorization"] = "Bearer " + key
        fields = {
            "model": self.model,
            "language": language,
            "response_format": "verbose_json",
            "timestamp_granularities[]": "word",
        }
        body, headers["Content-Type"] = _multipart(fields, audio)
        return urllib.request.Request(
            self.url.rstrip("/") + self.endpoint, data=body, method="POST", headers=headers
        )

    def words(self, answer: bytes) -> list[dict] | None:
        try:
            words = json.loads(answer)["words"]
            return [
                {
                    "word": str(w["word"]).strip(),
                    "start": round(float(w["start"]), 3),
                    "end": round(float(w["end"]), 3),
                }
                for w in words
            ] or None
        except ValueError, KeyError, TypeError:
            return None


# The adapter of each Transcription Provider, by its name: `[check.<name>]` in the voice file.
TRANSCRIPTION_ADAPTERS = {adapter.name: adapter for adapter in (OpenAICompatibleTranscription,)}


def transcribe(voice: Voice, audio: Path, timeout: int = 900) -> str:
    """What the Transcription Provider of the project hears in the audio, as plain text."""
    adapter = voice.check.transcription
    if not adapter.url:
        raise Unavailable(f"{adapter.where}: no url in [check.{adapter.name}] of {voice.file}")
    req = adapter.request(audio, voice.language, _key(adapter, voice.root, Unavailable))
    try:
        answer = _answer(req, timeout)
    except Failed as failed:
        raise Unavailable(f"{adapter.where}: {failed}") from None
    return adapter.text(answer)


def timed_words(voice: Voice, audio: Path, timeout: int = 900) -> list[dict] | None:
    """The words of the whole voice with their start and end in seconds, as the Transcription
    Provider times them (`verbose_json` with word timestamps for openai-compatible); None if it
    cannot, does not answer, has no url or `words = false` in [check] turns the call off: the
    timings are then written without words."""
    adapter = voice.check.transcription
    if not adapter.url or not voice.check.words:
        return None
    try:
        req = adapter.words_request(audio, voice.language, _key(adapter, voice.root, Unavailable))
        if req is None:
            return None
        return adapter.words(_answer(req, timeout))
    except Unavailable, Failed:
        return None
