"""One registry per kind of Provider, the kinds of `[providers]` of reelforge.toml: the adapters
the engine knows for that kind, by name, in order (the first is the default). Each adapter
declares its name and `schema`, the dataclass of its settings section [<kind>.<name>], None if it
has none. reelforge.toml loading, `reelforge init` and `reelforge provider set` accept the names
and require the settings through here (config.py), so an adapter added to a registry is accepted
by all three.

The Image Providers are images.ADAPTERS and the Renderers renderer.ADAPTERS, read when first
asked for: those modules import the configuration, which must load without them. The Speech and
Transcription Providers live in the voice skill, which the engine does not import: their
registries keep the names declared here, which a test pins to the adapters of the skill."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from importlib import import_module


@dataclass(frozen=True)
class Registry:
    """The Providers of one kind of work: how it is named to a person (GLOSSARY.md) and its
    adapters by name."""

    term: str
    adapters: Callable[[], Mapping[str, object]]

    @property
    def names(self) -> tuple[str, ...]:
        """The names the engine knows for this kind, the default first."""
        return tuple(self.adapters())

    def schema(self, name: str) -> type | None:
        """The dataclass of the settings of the Provider `name`; None if it has none."""
        return getattr(self.adapters().get(name), "schema", None)

    def with_settings(self) -> dict[str, type]:
        """The Providers of this kind that have settings, by name, with their dataclass."""
        return {name: schema for name in self.names if (schema := self.schema(name))}


def _adapters_of(module: str) -> Callable[[], Mapping[str, object]]:
    """The ADAPTERS of the engine module `module`, imported when first asked for."""
    return lambda: import_module(f"{__package__}.{module}").ADAPTERS


def _declared(*names: str) -> Callable[[], Mapping[str, object]]:
    """Names whose adapters live outside the engine: no settings in reelforge.toml."""
    return lambda: dict.fromkeys(names)


REGISTRIES = {
    "speech": Registry("Speech Provider", _declared("elevenlabs", "openai-compatible")),
    "transcription": Registry("Transcription Provider", _declared("openai-compatible")),
    "images": Registry("Image Provider", _adapters_of("images")),
    "renderer": Registry("Renderer", _adapters_of("renderer")),
}


class Names(Mapping[str, tuple[str, ...]]):
    """The names the engine knows, by kind, read from the registries each time."""

    def __getitem__(self, kind: str) -> tuple[str, ...]:
        return REGISTRIES[kind].names

    def __iter__(self) -> Iterator[str]:
        return iter(REGISTRIES)

    def __len__(self) -> int:
        return len(REGISTRIES)
