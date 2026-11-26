"""The project configuration: reelforge.toml at the root of the project, found by walking up
from the current folder. It says where content, renders, examples and the brand pack live, what
the state folders are called, the page type, the content language and the formats usually
produced. Folders are relative to the file. The engine reads its folders only from here: if the
file or a field is missing it stops with `ConfigError`, never with a guessed value.

    [folders]
    content = "social/content"    # texts and facts of the posts, one folder per state
    renders = "social/out"        # HyperFrames projects and renders, regenerable
    examples = "social/examples"  # trial posts (--example), never with the real posts
    brand = "social/assets/brand" # the brand pack
    reference = "social/reference"  # optional: the copy of the example projects

    [states]
    drafts = "drafts"
    approved = "approved"
    published = "published"

    [page]
    type = "educational"
    language = "en"               # the language of the posts, a code of reelforge/language.py
    formats = ["reel", "carousel", "image"]

    [post_types.startup]           # optional: the post types, with their default model
    model = "startup"
    facts_command = ["python3", "facts.py"]  # optional: the source of the facts

    [providers]                    # optional: the Provider of each kind of work
    speech = "elevenlabs"          # or "openai-compatible"
    transcription = "openai-compatible"
    images = "codex"               # or "openai-compatible"
    renderer = "hyperframes"

    [images.openai-compatible]     # only with images = "openai-compatible"
    url = "http://localhost:8080"  # the address of the server, without /v1
    model = "gpt-image-1"
    key_env = "IMAGES_API_KEY"     # the name of the variable with the key, never the key
    size = "1024x1024"             # optional: without it the server picks

The post types and the Providers are the only optional tables. Without post types no type is
declared and `reelforge facts` says so. Without [providers], or without one of its kinds, the
kind takes its default, the values above; an unknown kind or name stops with the accepted ones.
The settings of the Image Provider are required only when the project chooses openai-compatible:
codex has none.
Among the folders only `reference` is optional, the reference of the example projects
(reference.py): without it, `reelforge reference` says it is missing.

`page.language` is required: the engine writes some fixed texts into the posts (the swipe hint,
the label of a source, default tags) and picks them in that language (language.py). There is no
default, so a project never gets posts in a language it did not choose.

The source of the facts is a command, a list or a string split like the shell does (but with no
shell), run from the project root with the post identifier appended: it writes the facts as JSON
on stdout (facts.py checks them). Without a source the post starts with empty facts.
"""

import shlex
import tomllib
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .language import LANGUAGES

FILE = "reelforge.toml"
# The page types the engine can make: for now only the educational page.
PAGE_TYPES = ("educational",)
# The formats: the reel, the carousel and the single image.
FORMATS = ("reel", "carousel", "image")
FOLDERS = {
    "content": "the content folder",
    "renders": "the renders folder",
    "examples": "the examples folder",
    "brand": "the brand pack folder",
}
STATES = {
    "drafts": "the drafts folder",
    "approved": "the approved posts folder",
    "published": "the published posts folder",
}
# The Providers by kind of work: the names the engine knows, the default first.
PROVIDERS = {
    "speech": ("elevenlabs", "openai-compatible"),
    "transcription": ("openai-compatible",),
    "images": ("codex", "openai-compatible"),
    "renderer": ("hyperframes",),
}
# The settings of the openai-compatible Image Provider, the required ones with their meaning.
IMAGE_SETTINGS = {
    "url": "the address of the server, without /v1",
    "model": "the image model of the server",
    "key_env": "the name of the variable with the key",
}


@dataclass(frozen=True)
class ImageSettings:
    """The settings of the openai-compatible Image Provider, [images.openai-compatible]: its
    server, its model, the name of the variable with its key (the key itself is never in the
    file) and the size of the images, None to let the server pick."""

    url: str
    model: str
    key_env: str
    size: str | None = None


@dataclass(frozen=True)
class PostType:
    """A post type: its default model and the command that writes its facts, if any."""

    model: str
    facts_command: tuple[str, ...] | None = None


class ConfigError(Exception):
    """The configuration is missing, unreadable or lacks a field: the message says which."""


@dataclass(frozen=True)
class Config:
    root: Path
    content: Path
    renders: Path
    examples: Path
    brand: Path
    drafts: str
    approved: str
    published: str
    page_type: str
    formats: tuple[str, ...]
    # The content language of the posts, a code of language.LANGUAGES.
    language: str
    post_types: dict[str, PostType] = field(default_factory=dict)
    # The versioned copy of the example projects (reference.py), if the project keeps one.
    reference: Path | None = None
    # The Provider of each kind of work, by kind: every kind of PROVIDERS, in that order.
    providers: dict[str, str] = field(
        default_factory=lambda: {kind: names[0] for kind, names in PROVIDERS.items()}
    )
    # The settings of the Image Provider, only when it is openai-compatible.
    image_settings: ImageSettings | None = None

    @property
    def states(self) -> tuple[str, str, str]:
        return (self.drafts, self.approved, self.published)


def find(start: Path) -> Path:
    """The reelforge.toml of `start` or of the first folder above it that has one."""
    for folder in (start, *start.parents):
        if (folder / FILE).is_file():
            return folder / FILE
    raise ConfigError(
        f"{FILE} is missing: it is not in {start} nor in a folder above. Write it at the root of "
        "the project (reelforge/config.py has an example)"
    )


def load(start: Path | None = None) -> Config:
    """The configuration of the project that contains `start` (the current folder, without)."""
    file = find((start or Path.cwd()).resolve())
    try:
        data = tomllib.loads(file.read_text())
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{file}: not valid TOML ({error})") from error
    except OSError as error:
        raise ConfigError(f"{file}: cannot be read ({error})") from error

    def text(table: str, key: str, meaning: str) -> str:
        section = data.get(table)
        value = section.get(key) if isinstance(section, dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"{file}: {table}.{key} is missing ({meaning}), a non-empty string")
        return value

    folders = {key: file.parent / text("folders", key, m) for key, m in FOLDERS.items()}
    reference = (data.get("folders") or {}).get("reference")
    if reference is not None and (not isinstance(reference, str) or not reference.strip()):
        raise ConfigError(
            f"{file}: folders.reference (the reference of the example projects), if present, is "
            "a non-empty string"
        )
    states = {key: text("states", key, meaning) for key, meaning in STATES.items()}
    seen: set[str] = set()
    for key, name in states.items():
        if Path(name).name != name or name in (".", ".."):
            raise ConfigError(f"{file}: states.{key} is «{name}», a folder name without «/»")
        if name in seen:
            raise ConfigError(f"{file}: states.{key} is «{name}», like a state before it")
        seen.add(name)
    page_type = text("page", "type", "the page type")
    if page_type not in PAGE_TYPES:
        raise ConfigError(
            f"{file}: page.type is «{page_type}», but the engine can only make "
            f"{', '.join(PAGE_TYPES)}"
        )
    language = text("page", "language", "the language of the posts")
    if language not in LANGUAGES:
        raise ConfigError(
            f"{file}: page.language is «{language}», but the engine knows only "
            f"{', '.join(LANGUAGES)} (reelforge/language.py)"
        )
    page = data.get("page")
    formats = page.get("formats") if isinstance(page, dict) else None
    if (
        not isinstance(formats, list)
        or not formats
        or any(f not in FORMATS for f in formats)
        or len(set(formats)) != len(formats)
    ):
        raise ConfigError(
            f"{file}: page.formats (the formats usually produced) is a list without repeats "
            f"among {', '.join(FORMATS)}"
        )
    providers = _providers(file, data.get("providers", {}))
    return Config(
        root=file.parent,
        **folders,
        **states,
        page_type=page_type,
        formats=tuple(formats),
        language=language,
        post_types=_post_types(file, data.get("post_types", {})),
        reference=file.parent / reference if reference is not None else None,
        providers=providers,
        image_settings=(
            _image_settings(file, data.get("images"))
            if providers["images"] == "openai-compatible"
            else None
        ),
    )


def _image_settings(file: Path, table: object) -> ImageSettings:
    """The settings of [images.openai-compatible], each required one present."""
    where = "images.openai-compatible"
    section = table.get("openai-compatible") if isinstance(table, dict) else None
    if not isinstance(section, dict):
        raise ConfigError(
            f"{file}: {where} is missing (the settings of the Image Provider chosen in "
            "providers.images), a table with url, model and key_env"
        )
    for key, meaning in IMAGE_SETTINGS.items():
        value = section.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"{file}: {where}.{key} is missing ({meaning}), a non-empty string")
    size = section.get("size")
    if size is not None and (not isinstance(size, str) or not size.strip()):
        raise ConfigError(
            f"{file}: {where}.size (the size of the images, like 1024x1024), if present, is a "
            "non-empty string"
        )
    return ImageSettings(**{key: section[key] for key in IMAGE_SETTINGS}, size=size)


def _providers(file: Path, table: object) -> dict[str, str]:
    """The Provider of each kind of work: the one of [providers], else the default."""
    kinds = ", ".join(PROVIDERS)
    if not isinstance(table, dict):
        raise ConfigError(
            f"{file}: providers is a table of Providers by kind: the kinds are {kinds}"
        )
    for kind, name in table.items():
        if kind not in PROVIDERS:
            raise ConfigError(
                f"{file}: providers.{kind} is not a kind of Provider: the kinds are {kinds}"
            )
        names = PROVIDERS[kind]
        if name not in names:
            raise ConfigError(
                f"{file}: providers.{kind} is «{name}», but the engine knows only "
                f"{', '.join(names)}"
            )
    return {kind: table.get(kind, names[0]) for kind, names in PROVIDERS.items()}


def _post_types(file: Path, table: object) -> dict[str, PostType]:
    """The post types of [post_types], in the order of the file."""
    if not isinstance(table, dict):
        raise ConfigError(f"{file}: post_types is a table of post types")
    types = {}
    for key, declared in table.items():
        where = f"post_types.{key}"
        if not isinstance(declared, dict):
            raise ConfigError(
                f"{file}: {where} is a table with model and, optionally, facts_command"
            )
        model = declared.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ConfigError(f"{file}: {where}.model is missing (the default model), a string")
        command = declared.get("facts_command")
        if isinstance(command, str):
            command = shlex.split(command)
        if command is not None and (
            not isinstance(command, list)
            or not command
            or any(not isinstance(part, str) or not part for part in command)
        ):
            raise ConfigError(
                f"{file}: {where}.facts_command (the source of the facts) is a non-empty command, "
                "a list of strings or a string"
            )
        types[key] = PostType(model, tuple(command) if command is not None else None)
    return types


@cache
def project() -> Config:
    """The configuration of the project of the current folder, read once per process."""
    return load()
