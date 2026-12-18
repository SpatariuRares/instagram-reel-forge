"""The project configuration: reelforge.toml at the root of the project, found by walking up
from the current folder. It says where content, renders, examples and the brand pack live, what
the state folders are called, the page type, the content language and the formats usually
produced. Folders are relative to the file. The engine reads its folders only from here: if the
file or a field is missing it stops with `ConfigError`, never with a guessed value.

    python_path = ["social"]      # optional: the folders of the brand pack modules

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
    type = "educational"          # a Page Type Preset of reelforge/page_types/
    language = "en"               # the language of the posts, a code of reelforge/language.py
    formats = ["reel", "carousel", "image"]  # optional: without, those of the preset
    account = "my.page"           # optional: the Instagram account `reelforge record` writes

    [post_types.startup]           # optional: the post types, with their default model
    model = "startup"
    facts_command = ["python3", "facts.py"]  # optional: the source of the facts

    [providers]                    # optional: the Provider of each kind of work
    speech = "elevenlabs"          # or "openai-compatible"
    transcription = "openai-compatible"
    images = "codex"               # or "openai-compatible", "agy", or a list like ["agy", "codex"]
    renderer = "hyperframes"

    [images.openai-compatible]     # only with images = "openai-compatible"
    url = "http://localhost:8080"  # the address of the server, without /v1
    model = "gpt-image-1"
    key_env = "IMAGES_API_KEY"     # the name of the variable with the key, never the key
    size = "1024x1024"             # optional: without it the server picks

    [checks]                       # optional: project check commands run by `reelforge check`
    commands = [["python3", "check.py"]]  # run from the project root with the post id appended
    after_render = [["python3", "layout.py"]]  # run by `reelforge render` once the media are
                                   # written, with the rendered folder of the post appended

    [reader_test]                  # optional: the reader test of carousel texts before the
    variants = 10                  # render (reader_settings.py has every key)
    criteria = ["clear", "useful"]
    scale = { min = 0, max = 2, step = 0.5 }
    threshold = 3
    [reader_test.profiles.dev-junior]  # one table per ideal reader of the page
    file = "readers/dev-junior.md"

`python_path` lists the folders where the Python modules the brand pack names live (`[cover] art`
and `[texts] rules` of brand.toml): they go in front of `sys.path`, in the order given, before the
brand pack is loaded, so a plain `uv tool install` of the engine imports them. Only the folders
listed: the brand pack folder is not added on its own. A folder that does not exist stops with
`ConfigError`; without `python_path` the modules must be importable by the interpreter already.

The post types, the Providers and `[checks]` are the optional tables. Without post types no type is
declared and `reelforge facts` says so. Without [providers], or without one of its kinds, the
kind takes its default, the values above; an unknown kind or name stops with the accepted ones.
`reelforge provider set <kind> <name>` changes one without editing the file by hand (provider.py).
`providers.images` alone takes one name or a list of names in order of preference: the first is
the default, and an image command can pick another declared one for a single run (images.py).
The settings of an Image Provider are required only when the project declares openai-compatible:
codex and agy have none.
Among the folders only `reference` is optional, the reference of the example projects
(reference.py): without it, `reelforge reference` says it is missing.

`page.type` is one of the Page Type Presets the engine ships (reelforge/page_types/): loading
the configuration resolves it into `Config.preset`, what the page type switches (the default model,
formats, post type, critiques, copy rules and main metric), with the fields the `[preset]` table
of the brand pack overrides (brand.py), checked by page_types. Without `page.formats` the preset's
formats apply; with it, it wins.

`page.language` is required: the engine writes some fixed texts into the posts (the swipe hint,
the label of a source, default tags) and picks them in that language (language.py). There is no
default, so a project never gets posts in a language it did not choose.

The source of the facts is a command, a list or a string split like the shell does (but with no
shell), run from the project root with the post identifier appended: it writes the facts as JSON
on stdout (facts.py checks them). Without a source the post starts with empty facts.
"""

import shlex
import sys
import tomllib
from dataclasses import MISSING, Field, dataclass, field, fields
from functools import cache
from pathlib import Path

from . import page_types, reader_settings
from .language import LANGUAGES
from .page_types import FORMATS, Preset, known_formats
from .registry import REGISTRIES, VOICE_SECTIONS, Names, required_settings
from .registry import filled as _filled

FILE = "reelforge.toml"
# The file of the brand pack, in folders.brand (brand.py): config reads only its [preset] table.
BRAND_FILE = "brand.toml"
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
# The Providers by kind of work: the names the Engine knows, the default first, those of the
# adapters of its registry (registry.py).
PROVIDERS = Names()
# How each kind of work is named to a person: the Provider of the kind, as GLOSSARY.md calls it.
KIND_TERMS = {kind: registry.term for kind, registry in REGISTRIES.items()}


def joined(items: list[str]) -> str:
    """«a», «a and b», «a, b and c»: the lines that name several keys."""
    return " and ".join([", ".join(items[:-1]), items[-1]] if len(items) > 1 else items)


def voice_file_section(name: str) -> str:
    """The section the brand pack voice file needs for the Speech Provider `name`, with its
    required keys: one sentence for the to-do of `reelforge init` and the reminder of
    `reelforge provider set`."""
    keys = [f"{key} ({what})" for key, what in VOICE_SECTIONS[name].items()]
    return (
        "the brand pack voice file, the speech_voice key of [knowledge] in brand.toml, needs the "
        f"section [{name}] with {joined(keys)}"
    )


# The keys of [checks]: the commands of `reelforge check` and those after the render.
CHECK_KEYS = ("commands", "after_render")


@dataclass(frozen=True)
class ImageSettings:
    """The settings of the openai-compatible Image Provider, [images.openai-compatible], the
    `schema` its adapter declares (images.OpenAICompatible): its
    server, its model, the name of the variable with its key (the key itself is never in the
    file) and the size of the images, None to let the server pick. Each one is a string; the
    `what` of its metadata says what it is, for the line that says it is missing or wrong, and
    the `label` how `reelforge info` names it, if not by its name. The ones without a default are
    required."""

    url: str = field(metadata={"what": "the address of the server, without /v1"})
    model: str = field(metadata={"what": "the image model of the server"})
    key_env: str = field(
        metadata={"what": "the name of the variable with the key", "label": "key in"}
    )
    size: str | None = field(
        default=None, metadata={"what": "the size of the images, like 1024x1024"}
    )


def described(keys: list[Field]) -> str:
    """The settings `keys`, each with what it is: «url (the address of the server…) and …»."""
    return joined([f"{key.name} ({key.metadata['what']})" for key in keys])


@dataclass(frozen=True)
class PostType:
    """A post type: its default model and the command that writes its facts, if any."""

    model: str
    facts_command: tuple[str, ...] | None = None


class ConfigError(Exception):
    """The configuration is missing, unreadable or lacks a field: the message says which."""


# Engine models renamed in English: the old name stops with the new one, never guessed.
RENAMED_MODELS = {"spiegazione": "explainer"}


def renamed_model(old: str) -> str:
    """What to say about a model still called by its old name (RENAMED_MODELS)."""
    return f"«{old}» is now «{RENAMED_MODELS[old]}»: rename it"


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
    providers: dict[str, str] = field(default_factory=lambda: provider_table({}))
    # The declared Image Providers, providers.images, in order of preference: the first is the
    # default, providers["images"].
    image_providers: tuple[str, ...] = field(default_factory=lambda: (PROVIDERS["images"][0],))
    # The settings of each declared Image Provider that has some, by name.
    image_settings_of: dict[str, ImageSettings] = field(default_factory=dict)
    # The folders of the brand pack modules, in front of sys.path in this order (python_path).
    python_path: tuple[Path, ...] = ()
    # The Page Type Preset of page_type, resolved (page_types/).
    preset: Preset | None = None
    # The project check commands run by `reelforge check` after the engine rules pass.
    checks: tuple[tuple[str, ...], ...] = ()
    # The project check commands run by `reelforge render` on the rendered folder of the post.
    after_render_checks: tuple[tuple[str, ...], ...] = ()
    # The Instagram account of the page (page.account), the default of `reelforge record`.
    account: str | None = None
    # The [reader_test] table, checked in shape (reader_settings.declared), or None without it.
    reader_test: dict | None = None

    @property
    def states(self) -> tuple[str, str, str]:
        return (self.drafts, self.approved, self.published)

    @property
    def image_settings(self) -> ImageSettings | None:
        """The settings of the default Image Provider, only when it has some."""
        return self.image_settings_of.get(self.providers["images"])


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
        content = file.read_text()
    except OSError as error:
        raise ConfigError(f"{file}: cannot be read ({error})") from error
    return parse(file, content)


def parsed_tables(file: Path, content: str) -> dict:
    """The TOML tables of `content`, the text of `file`, parsed; not TOML, a ConfigError that
    says so."""
    try:
        return tomllib.loads(content)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{file}: not valid TOML ({error})") from error


def parse(file: Path, content: str) -> Config:
    """The configuration written in `content` as if it were the text of `file`: how the engine
    reads reelforge.toml, also for a text not written yet (`reelforge provider set` checks the
    new one before writing it)."""
    data = parsed_tables(file, content)

    def text(table: str, key: str, meaning: str) -> str:
        return _text(file, data.get(table), table, key, meaning)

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
    if page_type not in page_types.names():
        raise ConfigError(
            f"{file}: page.type is «{page_type}», but the engine can only make "
            f"{', '.join(page_types.names())}"
        )
    # The brand pack can override fields of the preset ([preset] of brand.toml).
    brand_file = folders["brand"] / BRAND_FILE
    override = _override(brand_file)
    try:
        preset = page_types.resolved(page_type, override)
    except ValueError as error:
        raise ConfigError(f"{brand_file}: {error}") from error
    language = text("page", "language", "the language of the posts")
    if language not in LANGUAGES:
        raise ConfigError(
            f"{file}: page.language is «{language}», but the engine knows only "
            f"{', '.join(LANGUAGES)} (reelforge/language.py)"
        )
    # Without page.formats, those of the preset.
    formats = data["page"].get("formats", list(preset.formats))
    if not known_formats(formats):
        raise ConfigError(
            f"{file}: page.formats (the formats usually produced), if present, is a list without "
            f"repeats among {', '.join(FORMATS)}"
        )
    account = data["page"].get("account")
    if account is not None and (not isinstance(account, str) or not account.strip()):
        raise ConfigError(
            f"{file}: page.account (the Instagram account of the page), if present, is a "
            "non-empty string"
        )
    declared = _providers(file, data.get("providers", {}))
    image_providers = declared["images"]
    image_settings_of = {
        name: settings
        for name in image_providers
        if (settings := _image_settings(file, data.get("images"), name)) is not None
    }
    return Config(
        root=file.parent,
        **folders,
        **states,
        page_type=page_type,
        formats=tuple(formats),
        language=language,
        post_types=_post_types(file, data.get("post_types", {})),
        reference=file.parent / reference if reference is not None else None,
        providers={kind: names[0] for kind, names in declared.items()},
        image_providers=image_providers,
        image_settings_of=image_settings_of,
        python_path=_python_path(file, data.get("python_path")),
        preset=preset,
        checks=_checks(file, data.get("checks")),
        after_render_checks=_checks(file, data.get("checks"), "after_render"),
        account=account.strip().removeprefix("@") if account else None,
        reader_test=_reader_test(file, data.get("reader_test")),
    )


def _reader_test(file: Path, table: object) -> dict | None:
    """The [reader_test] table of `file`, checked by reader_settings, or None without one."""
    try:
        return reader_settings.declared(file, table)
    except reader_settings.SettingsError as error:
        raise ConfigError(str(error)) from error


def _override(file: Path) -> object:
    """The [preset] table of the brand pack `file`, brand.toml, as written: page_types checks it.
    A missing or broken brand.toml is for the brand pack to report (brand.load): here, none."""
    try:
        data = tomllib.loads(file.read_text())
    except OSError, tomllib.TOMLDecodeError:
        return None
    return data.get("preset")


def _python_path(file: Path, value: object) -> tuple[Path, ...]:
    """The folders of python_path, relative to the config, each one existing; none without it."""
    if value is None:
        return ()
    if not isinstance(value, list) or any(
        not isinstance(name, str) or not name.strip() for name in value
    ):
        raise ConfigError(
            f"{file}: python_path (the folders of the brand pack modules), if present, is a list "
            "of folders relative to the config, non-empty strings"
        )
    folders = tuple(file.parent / name for name in value)
    for name, folder in zip(value, folders, strict=True):
        if not folder.is_dir():
            raise ConfigError(
                f"{file}: python_path has «{name}», a folder that does not exist ({folder})"
            )
    return folders


def add_python_path(config: Config) -> None:
    """Puts the folders of python_path in front of sys.path, in their order, before the brand
    pack is loaded; a folder already on sys.path moves to the front, never twice."""
    folders = list(dict.fromkeys(str(folder) for folder in config.python_path))
    sys.path[:] = [*folders, *(entry for entry in sys.path if entry not in folders)]


def _text(file: Path, section: object, where: str, key: str, meaning: str) -> str:
    """The non-empty string `key` of the table `where` (`section`, if it is a table)."""
    value = section.get(key) if isinstance(section, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{file}: {where}.{key} is missing ({meaning}), a non-empty string")
    return value


def _image_settings(file: Path, table: object, name: str) -> ImageSettings | None:
    """The settings of the Image Provider `name` from its section [images.<name>], each required
    one present; None if its adapter declares none."""
    if (settings := REGISTRIES["images"].schema(name)) is None:
        return None
    where = f"images.{name}"
    section = table.get(name) if isinstance(table, dict) else None
    if not isinstance(section, dict):
        required = joined([key.name for key in required_settings(settings)])
        raise ConfigError(
            f"{file}: {where} is missing (the settings of the {KIND_TERMS['images']} chosen in "
            f"providers.images), a table with {required}"
        )
    absent, wrong = REGISTRIES["images"].setting_problems(name, section)
    for key in fields(settings):
        what = key.metadata["what"]
        if key in absent or (key in wrong and key.default is MISSING):
            raise ConfigError(f"{file}: {where}.{key.name} is missing ({what}), a non-empty string")
        if key in wrong:
            raise ConfigError(
                f"{file}: {where}.{key.name} ({what}), if present, is a non-empty string"
            )
    return settings(
        **{key.name: section[key.name] for key in fields(settings) if key.name in section}
    )


def provider_problem(kind: str, name: str) -> str | None:
    """Why `name` cannot be the Provider of `kind`, from providers.<kind>; None if it can. The
    same line for reelforge.toml, `reelforge init` and `reelforge provider set`."""
    if kind not in PROVIDERS:
        return f"providers.{kind} is not a kind of Provider: the kinds are {', '.join(PROVIDERS)}"
    if name not in (names := PROVIDERS[kind]):
        return f"providers.{kind} is «{name}», but the engine knows only {', '.join(names)}"
    return None


def provider_names(kind: str, value: object) -> tuple[str, ...]:
    """The Providers `value` declares for `kind`: one name, or for images a non-empty list of
    names without repeats, in order of preference. A wrong kind, name or list raises ConfigError
    with the line of provider_problem."""
    names = [value]
    if kind == "images" and isinstance(value, list):
        if (
            not value
            or len(set(map(str, value))) != len(value)
            or not all(isinstance(name, str) for name in value)
        ):
            raise ConfigError(
                "providers.images is one name or a list of names without repeats, in order of "
                f"preference, among {', '.join(PROVIDERS['images'])}"
            )
        names = value
    for name in names:
        if problem := provider_problem(kind, name):
            raise ConfigError(problem)
    return tuple(names)


def declared_providers(chosen: dict) -> dict[str, tuple[str, ...]]:
    """The Providers of every kind of work, in the order of PROVIDERS: those `chosen` gives (a
    list of Image Providers in order of preference), else the default, the first name the engine
    knows. A wrong kind or name raises ConfigError with the line of provider_problem."""
    declared = {kind: provider_names(kind, value) for kind, value in chosen.items()}
    return {kind: declared.get(kind, (names[0],)) for kind, names in PROVIDERS.items()}


def provider_table(chosen: dict) -> dict[str, str]:
    """The Provider of every kind of work (declared_providers), the first of each kind."""
    return {kind: names[0] for kind, names in declared_providers(chosen).items()}


def _providers(file: Path, table: object) -> dict[str, tuple[str, ...]]:
    """The Providers of each kind of work: those of [providers], else the default; the table
    is checked once."""
    if not isinstance(table, dict):
        raise ConfigError(
            f"{file}: providers is a table of Providers by kind: the kinds are "
            f"{', '.join(PROVIDERS)}"
        )
    try:
        return declared_providers(table)
    except ConfigError as error:
        raise ConfigError(f"{file}: {error}") from None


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
        if model in RENAMED_MODELS:
            raise ConfigError(f"{file}: {where}.model {renamed_model(model)}")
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


def _checks(file: Path, table: object, key: str = "commands") -> tuple[tuple[str, ...], ...]:
    """The project check commands under `key` of [checks] (`commands`, run by `reelforge check`,
    or `after_render`, run by `reelforge render`), each a non-empty list of non-empty strings."""
    if table is None:
        return ()
    if not isinstance(table, dict):
        raise ConfigError(f"{file}: checks is a table with commands, a list of check commands")
    for known in table:
        if known not in CHECK_KEYS:
            raise ConfigError(
                f"{file}: checks.{known} is not a key of [checks] (only {', '.join(CHECK_KEYS)})"
            )
    commands = table.get(key)
    if commands is None:
        return ()
    if not isinstance(commands, list):
        raise ConfigError(
            f"{file}: checks.{key} (the project check commands) is a list of commands, each "
            "a non-empty list of non-empty strings"
        )
    parsed: list[tuple[str, ...]] = []
    for index, command in enumerate(commands):
        if (
            not isinstance(command, list)
            or not command
            or not all(_filled(part) for part in command)
        ):
            raise ConfigError(
                f"{file}: checks.{key}[{index}] is not a valid check command: each command is "
                "a non-empty list of non-empty strings"
            )
        parsed.append(tuple(command))
    return tuple(parsed)


@cache
def project() -> Config:
    """The configuration of the project of the current folder, read once per process, with its
    python_path in front of sys.path: every command reads it before the brand pack."""
    config = load()
    add_python_path(config)
    return config
