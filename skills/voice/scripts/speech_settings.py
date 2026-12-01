"""The settings of the presenter's voice: the file of the `speech_voice` key of the
brand pack `[knowledge]` table, found through `reelforge info --json` from the project. The file
is TOML; `skills/voice/speech-voice.toml` is the template with every field. Without the key, the
file or a required field the skill stops with the reason: it never guesses a voice.

The Speech Provider is the project's (`providers.speech` of `reelforge info --json`). Its
settings are in the section of its name (`[elevenlabs]`, `[openai-compatible]`), with the fields
of its adapter (speech_providers.SPEECH_ADAPTERS); only that section is required, the others wait
for a change of provider.

The Transcription Provider that checks the takes is the project's too
(`providers.transcription`), with its settings in `[check.<provider>]` (the fields of its adapter
in speech_providers.TRANSCRIPTION_ADAPTERS) and the spellings it may write in `[check.same]`. The
check is optional: without the section, or without its `url`, it is skipped and the skill says so.

The Script Guide says how to write the script for the provider and its model, and whether the
model performs the tags (the `tags` flag of its front matter). The shipped ones are in
`skills/voice/guides/<provider>/<model>.md`, or `default.md` for a model without its own; the
provider's section may name the brand pack's own with `script_guide`, relative to the voice file.

Whether the voice is synthetic (`synthetic`) and the line that says so in the captions
(`ai_disclosure`) are optional: the project declares them, or turns them off by leaving them out."""

import dataclasses
import json
import shutil
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

from speech_providers import (
    SPEECH_ADAPTERS,
    TRANSCRIPTION_ADAPTERS,
    Adapter,
    ElevenLabs,
    OpenAICompatibleTranscription,
    SpeechAdapter,
    TranscriptionAdapter,
)

A = TypeVar("A", bound=Adapter)

KEY = "speech_voice"
TEMPLATE = Path(__file__).resolve().parent.parent / "speech-voice.toml"
# The Script Guides shipped with the adapters: <provider>/<model>.md, or <provider>/default.md for
# a model without its own.
GUIDES = Path(__file__).resolve().parent.parent / "guides"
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


# The settings of ElevenLabs were top-level before the sections: they are not read there.
TOP_LEVEL = tuple(setting.name for setting in dataclasses.fields(ElevenLabs))
# The settings of the check were directly in [check] before its sections: they are not read there.
FLAT_CHECK = ("url", "model", "key_env")


@dataclass(frozen=True)
class Check:
    """The check of the takes by the project's Transcription Provider, with the settings of
    `[check.<provider>]`."""

    # Without the provider's section, or without its url, the adapter has no url: the check is
    # skipped and the script says so.
    transcription: TranscriptionAdapter = field(default_factory=OpenAICompatibleTranscription)
    # Spellings the provider may write for the same word ("start-up" for "startup").
    same: dict[str, str] = field(default_factory=dict)
    # Whether the provider is asked once more, for the whole voice, to time its words (`words`
    # of timings.json, for the pose changes of the presenter): `words = false` in [check] saves
    # that call.
    words: bool = True

    @property
    def provider(self) -> str:
        """The name of the Transcription Provider of the project: the one of its adapter."""
        return self.transcription.name


@dataclass(frozen=True)
class Guide:
    """The Script Guide in use: how to write the script for the provider and its model."""

    path: Path
    performed: bool  # the model performs the [tags]; if not, they are taken out of the text


@dataclass(frozen=True)
class Voice:
    file: Path
    root: Path  # the project root, for the local environment files with the keys
    name: str
    language: str
    speech: SpeechAdapter  # the Speech Provider of the project, with its section's settings
    guide: Guide  # the Script Guide of the provider and its model
    seeds: tuple[int, ...] = (7, 11, 23)
    pass_ratio: float = 0.93
    design: str | None = None
    synthetic: bool | None = None  # what the settings declare; unset, nothing is declared
    ai_disclosure: str | None = None  # the caption line that says the voice is AI, if any
    check: Check = field(default_factory=Check)
    names: dict[str, str] = field(default_factory=lambda: dict(NAMES))

    @property
    def provider(self) -> str:
        """The name of the Speech Provider of the project: the one of its adapter, `speech`."""
        return self.speech.name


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


def _text(data: dict, key: str, where: Path, what: str, section: str | None = None) -> str:
    value = data.get(key)
    name = f"[{section}] {key}" if section else key
    if not isinstance(value, str) or not value.strip():
        raise SettingsError(f"{where}: {name} is missing: {what}")
    if value.strip().startswith("<"):
        raise SettingsError(f"{where}: {name} is still the template's placeholder: {what}")
    return value.strip()


def _speech(data: dict, provider: str, file: Path) -> SpeechAdapter:
    """The adapter of the Speech Provider, with the settings of the section of its name."""
    why = f"the settings of the Speech Provider {provider} (providers.speech of reelforge.toml)"
    section = data.get(provider)
    if not isinstance(section, dict):
        raise SettingsError(f"{file}: [{provider}] is missing: {why}")
    return _with_settings(SPEECH_ADAPTERS[provider], section, file, provider)


# A TypeVar, not `def _with_settings[A: Adapter]`: the scripts run on Python 3.11.
def _with_settings(adapter: type[A], section: dict, file: Path, name: str) -> A:  # noqa: UP047
    """The adapter with the settings of its section `[name]`: the required ones, and the optional
    ones the section has; the `what` of each says what is missing or wrong."""
    found = {}
    for setting in dataclasses.fields(adapter):
        if setting.default is dataclasses.MISSING or setting.name in section:
            what = setting.metadata["what"]
            found[setting.name] = _text(section, setting.name, file, what, name)
    return adapter(**found)


def _provider(project: dict, kind: str, adapters: dict, default: str) -> str:
    """The project's Provider of a kind of work (`providers.<kind>` of `reelforge info --json`),
    which must have an adapter. A reelforge older than the [providers] table has the default."""
    provider = project.get("providers", {}).get(kind, default)
    if provider not in adapters:
        raise SettingsError(
            f"providers.{kind} is «{provider}», but the voice skill knows only "
            f"{', '.join(adapters)}"
        )
    return provider


def _check(data: dict, provider: str, file: Path) -> Check:
    """The Transcription Provider with the settings of `[check.<provider>]`, if they have its
    url (an empty one is none); the spellings of `[check.same]`. The settings of the check
    directly in `[check]` (FLAT_CHECK), from before the sections, and a `[check.<provider>]`
    that is not a table stop the skill."""
    check = data.get("check", {})
    flat = [key for key in FLAT_CHECK if key in check]
    if flat:
        raise SettingsError(
            f"{file}: {', '.join(flat)} directly in [check]: move them under [check.{provider}], "
            "the section of the Transcription Provider of the project"
        )
    section = check.get(provider, {})
    if not isinstance(section, dict):
        raise SettingsError(
            f"{file}: [check.{provider}] is not a table: the settings of the Transcription "
            f"Provider {provider} (providers.transcription of reelforge.toml)"
        )
    url = section.get("url")
    adapter = TRANSCRIPTION_ADAPTERS[provider]
    # An empty url is no url: the check is skipped, as without one.
    if url is None or (isinstance(url, str) and not url.strip()):
        transcription = adapter()
    else:
        transcription = _with_settings(adapter, section, file, f"check.{provider}")
    words = check.get("words", True)
    if not isinstance(words, bool):
        raise SettingsError(
            f"{file}: [check] words is true or false: whether the Transcription Provider also "
            "times the words of voice.wav"
        )
    return Check(transcription=transcription, same=dict(check.get("same", {})), words=words)


def _moved(data: dict, provider: str, file: Path) -> None:
    """The settings of ElevenLabs at the top level (TOP_LEVEL) stop the skill. The line says which
    of them go under the section of the project's provider, and which are not settings of that
    provider at all."""
    moved = [key for key in data if key in TOP_LEVEL]
    if not moved:
        return
    known = {setting.name for setting in dataclasses.fields(SPEECH_ADAPTERS[provider])}
    ours = [key for key in moved if key in known]
    others = [key for key in moved if key not in known]
    said = []
    if ours:
        said.append(
            f"move {', '.join(ours)} under [{provider}], the section of the {provider} settings"
        )
    if others:
        verb = "is not a setting" if len(others) == 1 else "are not settings"
        said.append(f"{', '.join(others)} {verb} of {provider}")
    raise SettingsError(f"{file}: {', '.join(moved)} at the top level: {'; '.join(said)}")


def _guide(data: dict, provider: str, model: str, file: Path) -> Guide:
    """The Script Guide of the brand pack (`script_guide` in the provider's section, relative to
    the voice file), or the shipped one of the model, or the provider's default one."""
    if "script_guide" in data[provider]:
        what = "the brand pack's Script Guide, relative to the voice file"
        path = file.parent / _text(data[provider], "script_guide", file, what, provider)
        if not path.is_file():
            raise SettingsError(f"{file}: [{provider}] script_guide {path} does not exist: {what}")
    else:
        path = GUIDES / provider / f"{model}.md"
        if not path.is_file():
            path = GUIDES / provider / "default.md"
    return Guide(path=path, performed=_performed(path))


def _performed(path: Path) -> bool:
    """Whether the model performs the tags, from the `tags` flag of the front matter of a guide
    (between two `---` lines at the top): `performed` or `none`, never guessed."""
    lines = [line.strip() for line in path.read_text().splitlines()]
    head = lines[1 : lines.index("---", 1)] if lines[:1] == ["---"] and "---" in lines[1:] else []
    flags = dict(line.split(":", 1) for line in head if ":" in line)
    tags = flags.get("tags", "").strip()
    if tags not in ("performed", "none"):
        raise SettingsError(
            f"{path}: the front matter needs `tags: performed` (the model performs the tags) or "
            "`tags: none` (they are taken out of the text)"
        )
    return tags == "performed"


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

    provider = _provider(project, "speech", SPEECH_ADAPTERS, "elevenlabs")
    transcription_provider = _provider(
        project, "transcription", TRANSCRIPTION_ADAPTERS, "openai-compatible"
    )
    _moved(data, provider, file)
    speech = _speech(data, provider, file)
    disclosure = None
    if "ai_disclosure" in data:
        what = "the caption line that says the voice is AI, or no key to turn the check off"
        disclosure = _text(data, "ai_disclosure", file, what)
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
        ai_disclosure=disclosure,
        language=data.get("language") or project["page"]["language"],
        speech=speech,
        guide=_guide(data, provider, speech.model, file),
        seeds=seeds,
        pass_ratio=float(data.get("pass_ratio", Voice.pass_ratio)),
        design=data.get("design"),
        synthetic=data.get("synthetic"),
        check=_check(data, transcription_provider, file),
        names={**NAMES, **names},
    )
