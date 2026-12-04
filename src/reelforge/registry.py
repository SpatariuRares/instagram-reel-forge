"""One registry per kind of Provider, the kinds of `[providers]` of reelforge.toml: the adapters
the Engine knows for that kind, by name, in order (the first is the default). Each adapter
declares its name and `schema`, the dataclass of its settings section [<kind>.<name>], None if it
has none. reelforge.toml loading, `reelforge init` and `reelforge provider set` accept the names
and require the settings through here (config.py), so an adapter added to a registry is accepted
by all three.

The Image Providers are images.ADAPTERS and the Renderers renderer.ADAPTERS, read when first
asked for: those modules import the configuration, which must load without them. The Speech and
Transcription Providers live in the voice skill, which the Engine does not import: their
registries read the sections declared here for its adapters (VOICE_SECTIONS,
TRANSCRIPTION_SECTIONS), which tests pin to the adapters of the skill."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import MISSING, Field, dataclass, fields
from importlib import import_module


@dataclass(frozen=True)
class Registry:
    """The Providers of one kind of work: how it is named to a person (GLOSSARY.md) and its
    adapters by name."""

    term: str
    adapters: Callable[[], Mapping[str, object]]

    @property
    def names(self) -> tuple[str, ...]:
        """The names the Engine knows for this kind, the default first."""
        return tuple(self.adapters())

    def schema(self, name: str) -> type | None:
        """The dataclass of the settings of the Provider `name`; None if it has none."""
        return getattr(self.adapters().get(name), "schema", None)

    def setting_problems(self, name: str, section: dict) -> tuple[list[Field], list[Field]]:
        """What the Engine refuses in `section`, the settings given for the Provider `name`
        (setting_problems); nothing for a Provider without settings."""
        schema = self.schema(name)
        return ([], []) if schema is None else setting_problems(schema, section)

    def with_settings(self) -> dict[str, type]:
        """The Providers of this kind that have settings, by name, with their dataclass."""
        return {name: schema for name in self.names if (schema := self.schema(name))}


def required_settings(settings: type) -> list[Field]:
    """The settings of the dataclass `settings` a section must have: those without a default."""
    return [key for key in fields(settings) if key.default is MISSING]


def setting_problems(settings: type, section: dict) -> tuple[list[Field], list[Field]]:
    """What the Engine refuses in `section`, the values of the settings of the dataclass
    `settings`, in its order: the required settings absent, and the settings present whose value
    is not a non-empty string. The same check for reelforge.toml, `reelforge init` and
    `reelforge provider set`."""
    absent = [key for key in required_settings(settings) if section.get(key.name) is None]
    wrong = [
        key
        for key in fields(settings)
        if section.get(key.name) is not None and not filled(section[key.name])
    ]
    return absent, wrong


def filled(value: object) -> bool:
    """A setting the Engine accepts: a non-empty string."""
    return isinstance(value, str) and bool(value.strip())


def _adapters_of(module: str) -> Callable[[], Mapping[str, object]]:
    """The ADAPTERS of the Engine module `module`, imported when first asked for."""
    return lambda: import_module(f"{__package__}.{module}").ADAPTERS


# The required settings of each Speech Provider in its section of the brand pack voice file, with
# what each one is: the required fields of the adapters of the voice skill
# (skills/voice/scripts/speech_providers.py, SPEECH_ADAPTERS), the default first; a test keeps
# them the same.
VOICE_SECTIONS = {
    "elevenlabs": {"voice_id": "the id of the voice at ElevenLabs (My Voices, or the API)"},
    "openai-compatible": {
        "url": "the address of the server, without /v1",
        "voice": "the name of the voice on the server",
        "model": "the Speech Model of the server",
    },
}
# The required settings of each Transcription Provider in its section [check.<name>] of the voice
# file, the same way (TRANSCRIPTION_ADAPTERS of the voice skill).
TRANSCRIPTION_SECTIONS: dict[str, dict[str, str]] = {"openai-compatible": {}}


def _declared(sections: Mapping[str, object]) -> Callable[[], Mapping[str, object]]:
    """The Providers whose adapters live outside the Engine, by the sections declared for them,
    read each time: no settings in reelforge.toml."""
    return lambda: dict.fromkeys(sections)


REGISTRIES = {
    "speech": Registry("Speech Provider", _declared(VOICE_SECTIONS)),
    "transcription": Registry("Transcription Provider", _declared(TRANSCRIPTION_SECTIONS)),
    "images": Registry("Image Provider", _adapters_of("images")),
    "renderer": Registry("Renderer", _adapters_of("renderer")),
}


class Names(Mapping[str, tuple[str, ...]]):
    """The names the Engine knows, by kind, read from the registries each time."""

    def __getitem__(self, kind: str) -> tuple[str, ...]:
        return REGISTRIES[kind].names

    def __iter__(self) -> Iterator[str]:
        return iter(REGISTRIES)

    def __len__(self) -> int:
        return len(REGISTRIES)
