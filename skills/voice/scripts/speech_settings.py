"""The settings of the presenter's synthetic voice: the file of the `speech_voice` key of the
brand pack `[knowledge]` table, found through `reelforge info --json` from the project. The file
is TOML; `skills/voice/speech-voice.toml` is the template with every field. Without the key, the
file or a required field the skill stops with the reason: it never guesses a voice.

The Speech Provider is the project's (`providers.speech` of `reelforge info --json`). Its
settings are in the section of its name (`[elevenlabs]`, `[openai-compatible]`); only that
section is required, the others wait for a change of provider.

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


@dataclass(frozen=True)
class ElevenLabs:
    """The voice at ElevenLabs (`POST /v1/text-to-speech/{voice_id}`)."""

    voice_id: str  # My Voices, or the API
    model: str = "eleven_v3"  # performs the [tags] instead of reading them
    output_format: str = "mp3_44100_128"  # the only one of the free plan
    key_env: str = "ELEVENLABS_API_KEY"


@dataclass(frozen=True)
class OpenAICompatible:
    """The voice behind an OpenAI-compatible speech API (`POST <url>/v1/audio/speech`)."""

    url: str  # the address of the server, without /v1
    voice: str
    model: str
    key_env: str | None = None  # the name of the variable with its bearer key, if it wants one


# The settings of each Speech Provider, in the section of its name.
PROVIDERS = {"elevenlabs": ElevenLabs, "openai-compatible": OpenAICompatible}
# What each required setting is, for the line that says it is missing.
WHAT = {
    "voice_id": "the id of the voice at ElevenLabs",
    "url": "the address of the server, without /v1",
    "voice": "the name of the voice on the server",
    "model": "the speech model of the server",
}


@dataclass(frozen=True)
class Check:
    """Whisper, behind an OpenAI-compatible transcription API (`POST /v1/audio/transcriptions`)."""

    url: str | None = None  # without, the check is skipped and the script says so
    model: str = "small"
    key_env: str | None = None  # the name of the variable with its key, if it wants one
    # Spellings Whisper may write for the same word ("start-up" for "startup").
    same: dict[str, str] = field(default_factory=dict)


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
    provider: str  # the Speech Provider of the project, a key of PROVIDERS
    speech: ElevenLabs | OpenAICompatible  # its settings, from the section of its name
    guide: Guide  # the Script Guide of the provider and its model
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


def _text(data: dict, key: str, where: Path, what: str, section: str | None = None) -> str:
    value = data.get(key)
    name = f"[{section}] {key}" if section else key
    if not isinstance(value, str) or not value.strip():
        raise SettingsError(f"{where}: {name} is missing: {what}")
    if value.strip().startswith("<"):
        raise SettingsError(f"{where}: {name} is still the template's placeholder: {what}")
    return value.strip()


def _speech(data: dict, provider: str, file: Path) -> ElevenLabs | OpenAICompatible:
    """The settings of the Speech Provider, from the section of its name."""
    why = f"the settings of the Speech Provider {provider} (providers.speech of reelforge.toml)"
    section = data.get(provider)
    if not isinstance(section, dict):
        raise SettingsError(f"{file}: [{provider}] is missing: {why}")
    found = {}
    for setting in dataclasses.fields(PROVIDERS[provider]):
        if setting.default is dataclasses.MISSING or setting.name in section:
            what = WHAT.get(setting.name, why)
            found[setting.name] = _text(section, setting.name, file, what, provider)
    return PROVIDERS[provider](**found)


def _moved(data: dict, provider: str, file: Path) -> None:
    """The settings of ElevenLabs were top-level before the sections: they are not read there. The
    line says which of them go under the section of the project's provider, and which are not
    settings of that provider at all."""
    moved = [key for key in ("voice_id", "model", "output_format", "key_env") if key in data]
    if not moved:
        return
    known = {setting.name for setting in dataclasses.fields(PROVIDERS[provider])}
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
    return Guide(path=path, performed=_tags(path) == "performed")


def _tags(path: Path) -> str:
    """The `tags` flag of the front matter of a guide (between two `---` lines at the top): it
    says whether the model performs the tags, and it is never guessed."""
    lines = [line.strip() for line in path.read_text().splitlines()]
    head = lines[1 : lines.index("---", 1)] if lines[:1] == ["---"] and "---" in lines[1:] else []
    flags = dict(line.split(":", 1) for line in head if ":" in line)
    tags = flags.get("tags", "").strip()
    if tags not in ("performed", "none"):
        raise SettingsError(
            f"{path}: the front matter needs `tags: performed` (the model performs the tags) or "
            "`tags: none` (they are taken out of the text)"
        )
    return tags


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

    # A reelforge older than the [providers] table knows only ElevenLabs.
    provider = project.get("providers", {}).get("speech", "elevenlabs")
    if provider not in PROVIDERS:
        raise SettingsError(
            f"providers.speech is «{provider}», but the voice skill knows only "
            f"{', '.join(PROVIDERS)}"
        )
    _moved(data, provider, file)
    speech = _speech(data, provider, file)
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
        ai_disclosure=disclosure,
        language=data.get("language") or project["page"]["language"],
        provider=provider,
        speech=speech,
        guide=_guide(data, provider, speech.model, file),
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
