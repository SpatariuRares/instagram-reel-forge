"""The settings of the presenter's synthetic voice: the file of the `speech_voice` key of the
brand pack `[knowledge]` table, found through `reelforge info --json` from the project. The file
is TOML; `skills/voice/speech-voice.toml` is the template with every field. Without the key, the
file or a required field the skill stops with the reason: it never guesses a voice.

Whether the voice is synthetic (`synthetic`) and the line that says so in the captions
(`ai_disclosure`) are optional: the project declares them, or turns them off by leaving them out."""

import json
import shutil
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

KEY = "speech_voice"
TEMPLATE = Path(__file__).resolve().parent.parent / "speech-voice.toml"
# The names of the files the skill writes in the voices folder of a post; `[files]` of the
# settings may rename them, for a project that already has posts with other names.
NAMES = {
    "script": "script.json",  # the script, one block per line of the reel
    "voice": "voice",  # voice.wav and voice.mp3, the whole voice
    "timings": "timings.json",  # start and end of every block
    "line": "line",  # line-N.wav, one block cut and with its pause
    "takes": "takes",  # the folder of the attempts, one MP3 per seed
    "trial": "trial",  # takes/trial-…-<seed>.mp3, the variants of one sentence
}


class SettingsError(SystemExit):
    """The project or its voice settings are missing or wrong: the message says what to do."""


@dataclass(frozen=True)
class Check:
    """Whisper, behind an OpenAI-compatible transcription API (`POST /v1/audio/transcriptions`)."""

    url: str | None = None  # without, the check is skipped and the script says so
    model: str = "small"
    key_env: str | None = None  # the name of the variable with its key, if it wants one
    # Spellings Whisper may write for the same word ("start-up" for "startup").
    same: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Voice:
    file: Path
    root: Path  # the project root, for the local environment files with the keys
    name: str
    voice_id: str
    language: str
    model: str = "eleven_v3"
    output_format: str = "mp3_44100_128"
    key_env: str = "ELEVENLABS_API_KEY"
    seeds: tuple[int, ...] = (7, 11, 23)
    pass_ratio: float = 0.93
    design: str | None = None
    synthetic: bool | None = None  # what the settings declare; unset, nothing is declared
    ai_disclosure: str | None = None  # the caption line that says the voice is AI, if any
    check: Check = field(default_factory=Check)
    names: dict[str, str] = field(default_factory=lambda: dict(NAMES))


def info(cwd: Path | None = None) -> dict:
    """`reelforge info --json` of the project of cwd."""
    if shutil.which("reelforge") is None:
        raise SettingsError(
            "reelforge is not on PATH: install it at the plugin's version "
            "(uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v<version>)"
        )
    done = subprocess.run(
        ["reelforge", "info", "--json"], cwd=cwd, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        lines = (done.stderr or done.stdout).strip().splitlines()
        raise SettingsError(f"reelforge info: {lines[-1] if lines else done.returncode}")
    return json.loads(done.stdout)


def _text(data: dict, key: str, where: Path, what: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SettingsError(f"{where}: {key} is missing: {what}")
    if value.strip().startswith("<"):
        raise SettingsError(f"{where}: {key} is still the template's placeholder: {what}")
    return value.strip()


def load(project: dict) -> Voice:
    """The voice of the project described by `reelforge info --json`."""
    entry = project.get("knowledge", {}).get(KEY)
    brand_file = project.get("brand", {}).get("file", "brand.toml")
    if entry is None:
        raise SettingsError(
            f'no voice declared: add `{KEY} = "<file>"` to the [knowledge] table of '
            f"{brand_file} (template: {TEMPLATE})"
        )
    file = Path(entry["path"])
    if not entry.get("exists") or not file.is_file():
        raise SettingsError(f"knowledge.{KEY}: {file} does not exist (template: {TEMPLATE})")
    try:
        data = tomllib.loads(file.read_text())
    except tomllib.TOMLDecodeError as error:
        raise SettingsError(f"{file}: not TOML ({error})") from None

    disclosure = None
    if "ai_disclosure" in data:
        what = "the caption line that says the voice is AI, or no key to turn the check off"
        disclosure = _text(data, "ai_disclosure", file, what)
    check = data.get("check", {})
    names = data.get("files", {})
    unknown = set(names) - set(NAMES)
    if unknown:
        raise SettingsError(f"{file}: [files] has unknown names {sorted(unknown)}: {list(NAMES)}")
    seeds = tuple(data.get("seeds", Voice.seeds))
    if not seeds or not all(isinstance(s, int) for s in seeds):
        raise SettingsError(f"{file}: seeds is a non-empty list of integers")
    return Voice(
        file=file,
        root=Path(project["root"]),
        name=_text(data, "name", file, "the name of the voice, as the provider shows it"),
        voice_id=_text(data, "voice_id", file, "the id of the voice at the provider"),
        ai_disclosure=disclosure,
        language=data.get("language") or project["page"]["language"],
        model=data.get("model", Voice.model),
        output_format=data.get("output_format", Voice.output_format),
        key_env=data.get("key_env", Voice.key_env),
        seeds=seeds,
        pass_ratio=float(data.get("pass_ratio", Voice.pass_ratio)),
        design=data.get("design"),
        synthetic=data.get("synthetic"),
        check=Check(
            url=check.get("url"),
            model=check.get("model", Check.model),
            key_env=check.get("key_env"),
            same=dict(check.get("same", {})),
        ),
        names={**NAMES, **names},
    )
