"""`reelforge init`: a new project from the answers of its owner, reelforge.toml and a brand pack
skeleton in the current folder. It asks nothing: the `init` skill of the plugin asks the
questions, one at a time, and calls it with the answers, as flags or as a JSON file
(`--answers <file>`, the keys below; a flag wins over the file). So the command is the same for a
person, a skill and a test.

    language        the content language of the posts (`page.language`), required
    page_type       the page type, one of the Page Type Presets (reelforge/page_types/),
                    "educational" without; its preset gives the default formats and post type
    formats         the formats usually produced, among reel, carousel and image; without,
                    those of the preset
    name            the brand name, required unless brand_from gives it
    mark            an SVG with its viewBox; without, a placeholder to replace
    tokens          a CSS file of the tokens; without, a skeleton from `colors`
    colors          {background, text, accent, brand}: the colours of the skeleton tokens
    fonts           {display: {family, file, weight}, body: {…}}: the two woff2 fonts
    presenter       true: a [presenter] table and its folder, with the poses to draw
    post_types      {name: {model, facts_command}}: the post types and their source of facts;
                    without, the post type of the preset; without a model, that of the preset
    hashtags        the fixed hashtags of every caption; without, one from the name
    closing         the line before the hashtags; without, a default in the content language
    emoji           whether the captions have emoji (true without)
    voice           voice and tone, a few sentences, written into the brand pack voice file
    brand_from      a brand pack folder to copy instead of the skeleton (name may still change)
    folders         {content, renders, examples, brand}: where they live, relative to the root
    states          {drafts, approved, published}: the names of the state folders
    providers       {speech, transcription, images, renderer}: the Provider of each kind of work;
                    a kind not answered takes its default; one Image Provider (codex, agy or
                    openai-compatible), never a list. Flags: --speech, --transcription,
                    --images, --renderer
    images_settings {url, model, key_env, size}: the settings of images = "openai-compatible",
                    size optional; only for it; each a non-empty string. Flags: --images-url,
                    --images-model, --images-key-env, --images-size. A --images flag that
                    chooses another Image Provider than the file drops the file's settings

init always writes the whole [providers] table, every kind in the engine's order, and the
[images.<name>] section of an Image Provider with settings. The to-do list names the section the
brand pack voice file needs for the chosen Speech Provider.

If a reelforge.toml already exists here or in a folder above, init prints it (and its brand.toml)
and changes no file. If one of the files it would write already exists, or an answer is wrong (an
unknown Provider kind or name stops with the line reelforge.toml loading gives), it stops with the
reason and writes nothing. It writes the project into a temporary folder first and
loads it there with the engine's own readers, so what it writes is a project the engine reads.

A brand pack copied with `brand_from` names its files from the project root, like any brand pack:
its paths start with the name of its own folder (`brand/mark.svg` for a pack in `brand/`), which
init replaces with the brand folder of the new project.
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
from dataclasses import fields
from pathlib import Path

from . import brand, brand_texts, config, page_types
from .brand import FONT_ROLES, KNOWLEDGE
from .config import (
    FILE,
    IMAGE_SETTINGS,
    KIND_TERMS,
    PROVIDER_SETTINGS,
    PROVIDERS,
    ConfigError,
    described,
    provider_table,
    setting_problems,
    voice_file_section,
)
from .language import LANGUAGES
from .page_types import FORMATS
from .texts import HASHTAG

FOLDERS = {"content": "content", "renders": "out", "examples": "examples", "brand": "brand"}
STATES = {"drafts": "drafts", "approved": "approved", "published": "published"}
# The closing line of the captions without an answer, by content language.
CLOSING = {"en": "Follow for the next one.", "it": "Seguici per non perderti il prossimo."}
COLORS = {"background": "#f7f4ee", "text": "#1d1b18", "accent": "#e0a526"}
FONTS = {
    "display": {"family": "Brand Display", "file": "fonts/display.woff2", "weight": "700"},
    "body": {"family": "Brand Body", "file": "fonts/body.woff2", "weight": "400"},
}
# The poses of a new presenter, one per role the engine blocks ask for.
POSES = ("present", "hello", "explain", "point", "think", "celebrate")
ROLES = {
    "greet": "hello",
    "celebrate": "celebrate",
    "explain": "explain",
    "point": "point",
    "think": "think",
    "present": "present",
}
# The settings any Image Provider takes, the names of the images_settings answers.
IMAGE_KEYS = tuple(dict.fromkeys(f.name for kind in IMAGE_SETTINGS.values() for f in fields(kind)))
COLOR = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?")
# The answers that belong to the brand pack: with brand_from, only the name may change.
BRAND_ANSWERS = (
    "mark",
    "tokens",
    "colors",
    "fonts",
    "presenter",
    "hashtags",
    "closing",
    "emoji",
    "voice",
)

MARK = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <!-- A placeholder: replace it with the logo, an SVG with its viewBox. -->
  <rect x="4" y="4" width="24" height="24" rx="6" fill="var(--mark-fill)"
        stroke="var(--mark-outline)" stroke-width="2" />
</svg>
"""
TOKENS = """\
/* The tokens of the brand pack: the roles the engine blocks and formats read. */
:root {{
  --color-bg: {background};
  --color-bg-brand: {brand};
  --color-surface: #ffffff;
  --color-text: {text};
  --color-text-secondary: {text};
  --color-text-on-action: #ffffff;
  --color-action: {text};
  --color-accent: {accent};
  --color-accent-border: {accent};
  --lime-900: {text};
  --font-display: '{display}', sans-serif;
  --font-body: '{body}', sans-serif;
  --display-stretch: 100%;
  --display-weight: 800;
  --weight-bold: 700;
}}
"""
VOICE = """\
# Voice and tone

{voice}
"""


class InitError(Exception):
    """An answer is wrong or a file is in the way: the message says which, nothing is written."""


def main(argv: list[str]) -> None:
    """`reelforge init [flags]`: prints the existing configuration, or writes the new project
    and the list of what is left to do."""
    root = Path.cwd().resolve()
    try:
        existing = config.find(root)
    except ConfigError:
        existing = None
    if existing is not None:
        print(existing_project(existing))
        return
    try:
        answers = parse(argv)
        written, todo = write(root, answers)
    except InitError as error:
        sys.exit(f"reelforge init: {error}")
    print("\n".join(f"wrote {path.relative_to(root)}" for path in written))
    if todo:
        print("to do:\n" + "\n".join(f"- {line}" for line in todo))
    print("next: reelforge info, then reelforge facts <type> <id>, copy.json, reelforge fill <id>")


def existing_project(file: Path) -> str:
    """What init says on a configured project: the configuration and its brand pack, as they
    are."""
    lines = [
        f"{file} already exists: init changes no file. Edit it by hand, or remove it to start "
        "over. The configuration:",
        "",
        file.read_text().rstrip(),
    ]
    try:
        pack = config.load(file.parent).brand / brand.FILE
    except ConfigError:
        return "\n".join(lines)
    if pack.is_file():
        lines += ["", f"The brand pack, {pack}:", "", pack.read_text().rstrip()]
    return "\n".join(lines)


def parse(argv: list[str]) -> dict:
    """The answers of the flags over those of `--answers`, in the shape of the JSON file."""
    parser = argparse.ArgumentParser(prog="reelforge init", exit_on_error=False, allow_abbrev=False)
    parser.add_argument("--answers")
    for name in ("language", "name", "mark", "tokens", "closing", "voice"):
        parser.add_argument(f"--{name}")
    # The shipped page types, each with the description of its preset: what init offers.
    types = " ".join(
        f"{name}: {preset.description}" for name, preset in page_types.presets().items()
    )
    parser.add_argument("--page-type", help=f"the page type [{page_types.DEFAULT}]. {types}")
    parser.add_argument("--brand-from")
    parser.add_argument("--formats", help="comma-separated")
    parser.add_argument("--hashtags", help="separated by commas or spaces")
    parser.add_argument("--emoji", choices=("yes", "no"))
    parser.add_argument("--presenter", action=argparse.BooleanOptionalAction, default=None)
    for color in (*COLORS, "brand"):
        parser.add_argument(f"--{color}")
    for role in FONT_ROLES:
        for key in ("family", "file", "weight"):
            parser.add_argument(f"--{role}-{key}")
    parser.add_argument("--post-type", action="append", default=[], help="name[=model]")
    parser.add_argument("--facts-command", action="append", default=[], help="name=command")
    for key in FOLDERS:
        parser.add_argument(f"--{key}-folder")
    for key in STATES:
        parser.add_argument(f"--{key}")
    for kind in PROVIDERS:
        parser.add_argument(f"--{kind}", help=f"the {KIND_TERMS[kind]}")
    for key in IMAGE_KEYS:
        parser.add_argument(f"--images-{key.replace('_', '-')}")
    try:
        flags, rest = parser.parse_known_args(argv)
    except argparse.ArgumentError as error:
        raise InitError(str(error)) from error
    if rest:
        raise InitError(f"unknown arguments: {' '.join(rest)}")
    answers = _answers_file(flags.answers) if flags.answers else {}
    for table in (
        "colors",
        "fonts",
        "folders",
        "states",
        "post_types",
        "providers",
        "images_settings",
    ):
        if not isinstance(answers.get(table, {}), dict):
            raise InitError(f"{table} in the answers file is a JSON object")
    if not isinstance(answers.get("fonts", {}).get("display", {}), dict) or not isinstance(
        answers.get("fonts", {}).get("body", {}), dict
    ):
        raise InitError("fonts.display and fonts.body are objects with family, file and weight")
    plain = {
        "language": flags.language,
        "page_type": flags.page_type,
        "name": flags.name,
        "mark": flags.mark,
        "tokens": flags.tokens,
        "closing": flags.closing,
        "voice": flags.voice,
        "brand_from": flags.brand_from,
        "presenter": flags.presenter,
        "formats": flags.formats and [f.strip() for f in flags.formats.split(",") if f.strip()],
        "hashtags": flags.hashtags and re.split(r"[,\s]+", flags.hashtags.strip()),
        "emoji": None if flags.emoji is None else flags.emoji == "yes",
    }
    answers |= {key: value for key, value in plain.items() if value is not None}
    colors = {c: getattr(flags, c) for c in (*COLORS, "brand") if getattr(flags, c)}
    if colors:
        answers["colors"] = {**answers.get("colors", {}), **colors}
    for role in FONT_ROLES:
        font = {k: getattr(flags, f"{role}_{k}") for k in ("family", "file", "weight")}
        if font := {k: v for k, v in font.items() if v}:
            fonts = answers.setdefault("fonts", {})
            fonts[role] = {**fonts.get(role, {}), **font}
    for key in FOLDERS:
        if value := getattr(flags, f"{key}_folder"):
            answers.setdefault("folders", {})[key] = value
    for key in STATES:
        if value := getattr(flags, key):
            answers.setdefault("states", {})[key] = value
    for kind in PROVIDERS:
        if value := getattr(flags, kind):
            chosen = answers.setdefault("providers", {})
            # The settings in the file belong to the Provider the file chose: a flag that
            # chooses another one drops them, as it wins over the file.
            if kind in PROVIDER_SETTINGS and chosen.get(kind, value) != value:
                answers.pop(f"{kind}_settings", None)
            chosen[kind] = value
    for key in IMAGE_KEYS:
        if value := getattr(flags, f"images_{key}"):
            answers.setdefault("images_settings", {})[key] = value
    if flags.post_type or flags.facts_command:
        types = answers.setdefault("post_types", {})
        for declared in flags.post_type:
            name, _, model = declared.partition("=")
            # Without a model, the post type takes that of the preset (plan).
            types.setdefault(name, {})
            if model:
                types[name]["model"] = model
        for declared in flags.facts_command:
            name, sign, command = declared.partition("=")
            if not sign or not command.strip():
                raise InitError(f"--facts-command is name=command, not «{declared}»")
            types.setdefault(name, {})["facts_command"] = command
    return answers


def _answers_file(name: str) -> dict:
    try:
        answers = json.loads(Path(name).read_text())
    except OSError as error:
        raise InitError(f"the answers file {name} cannot be read ({error})") from error
    except json.JSONDecodeError as error:
        raise InitError(f"the answers file {name} is not valid JSON ({error})") from error
    if not isinstance(answers, dict):
        raise InitError(f"the answers file {name} is a JSON object of answers")
    return answers


def write(root: Path, answers: dict) -> tuple[list[Path], list[str]]:
    """Writes the project of `answers` in `root`: the files written and what is left to do."""
    files, copied, todo = plan(root, answers)
    targets = [root / name for name in files] + [root / name for name in copied]
    if in_the_way := [path for path in targets if path.exists()]:
        raise InitError(
            "these files already exist, init changes none of them: "
            + ", ".join(str(path.relative_to(root)) for path in in_the_way)
        )
    with tempfile.TemporaryDirectory() as scratch:
        staged = Path(scratch)
        _materialize(staged, files, copied)
        try:
            project = config.load(staged)
            brand.load(project.brand, staged)
            brand_texts.load(project.brand)
        except (ConfigError, brand_texts.BrandError) as error:
            raise InitError(f"the answers make a project the engine cannot read: {error}") from (
                error
            )
    _materialize(root, files, copied)
    return sorted(targets), todo


def _materialize(root: Path, files: dict[str, str], copied: dict[str, Path]) -> None:
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content)
    for name, source in copied.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, root / name)


def plan(root: Path, answers: dict) -> tuple[dict[str, str], dict[str, Path], list[str]]:
    """The files of the new project, relative to `root`: those written (name and text), those
    copied (name and source), and the to-do lines."""
    unknown = set(answers) - {
        "language",
        "page_type",
        "formats",
        "name",
        "brand_from",
        "post_types",
        "folders",
        "states",
        "providers",
        "images_settings",
        *BRAND_ANSWERS,
    }
    if unknown:
        raise InitError(f"unknown answers: {', '.join(sorted(unknown))}")
    folders = _names(answers, "folders", FOLDERS)
    states = _names(answers, "states", STATES)
    language = answers.get("language")
    if language not in LANGUAGES:
        raise InitError(
            f"language is the content language of the posts, one of {', '.join(LANGUAGES)}"
            + (f", not «{language}»" if language else "")
        )
    page_type = answers.get("page_type", page_types.DEFAULT)
    if page_type not in page_types.names():
        raise InitError(
            f"page_type is «{page_type}», but the engine makes {', '.join(page_types.names())}"
        )
    preset = page_types.resolved(page_type)
    formats = answers.get("formats", list(preset.formats))
    if not page_types.known_formats(formats):
        raise InitError(f"formats is a list without repeats among {', '.join(FORMATS)}")
    post_types = _post_types(
        answers.get("post_types", {preset.post_type: {"model": preset.model}}), preset.model
    )
    providers = _providers(answers.get("providers", {}))
    image_settings = _image_settings(providers["images"], answers.get("images_settings"))
    files = {
        FILE: _config_toml(
            folders, states, page_type, language, formats, post_types, providers, image_settings
        ),
    }
    voice = (
        f"for the voice of the reels: {voice_file_section(providers['speech'])} (for example "
        f"{_knowledge_path(folders['brand'], 'speech_voice')}; template: "
        "skills/voice/speech-voice.toml of the plugin)"
    )
    if answers.get("brand_from"):
        copied, pack, todo = _copied_brand(root, answers, folders["brand"])
        files[f"{folders['brand']}/{brand.FILE}"] = pack
        return files, copied, [*todo, voice]
    pack_files, todo = _skeleton(root, answers, folders["brand"], language)
    return files | pack_files, {}, [*todo, voice]


def _names(answers: dict, key: str, defaults: dict[str, str]) -> dict[str, str]:
    chosen = answers.get(key, {})
    if not isinstance(chosen, dict) or set(chosen) - set(defaults):
        raise InitError(f"{key} is a table with {', '.join(defaults)}")
    names = defaults | chosen
    for name, value in names.items():
        if not isinstance(value, str) or not value.strip() or Path(value).is_absolute():
            raise InitError(f"{key}.{name} is a folder relative to the project root")
    return names


def _post_types(declared: object, model: str) -> dict[str, dict]:
    """The declared post types, each without a model with `model`, the one of the preset."""
    if not isinstance(declared, dict) or not declared:
        raise InitError("post_types is a table of post types, {name: {model, facts_command}}")
    for name, post_type in declared.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise InitError(f"«{name}» is not a post type name: letters, digits, «_» and «-»")
        if not isinstance(post_type, dict) or set(post_type) - {"model", "facts_command"}:
            raise InitError(f"post_types.{name} is a table with model and facts_command")
    return {
        name: {"model": post_type.get("model") or model}
        | ({"facts_command": post_type["facts_command"]} if post_type.get("facts_command") else {})
        for name, post_type in declared.items()
    }


def _providers(chosen: dict) -> dict[str, str]:
    """The Provider of every kind of work, in the order of the engine: the chosen one, else the
    default. A wrong kind or name stops with the line reelforge.toml loading gives. init takes
    one Image Provider: a list would lose the settings of all but the first."""
    if isinstance(chosen.get("images"), list):
        raise InitError(
            "providers.images takes one Image Provider here: add the others later to "
            "providers.images of reelforge.toml, in order of preference"
        )
    try:
        return provider_table(chosen)
    except ConfigError as error:
        raise InitError(str(error)) from None


def _image_settings(name: str, given: object) -> dict[str, str]:
    """The settings of the Image Provider `name` for its section [images.<name>], each required
    one given and each given one a non-empty string, as reelforge.toml loading checks them; none
    for a Provider without settings (IMAGE_SETTINGS)."""
    settings = IMAGE_SETTINGS.get(name)
    if settings is None:
        if given is not None:
            raise InitError(
                f"images_settings are the settings of {', '.join(IMAGE_SETTINGS)}, but images is "
                f"{name}, which has none"
            )
        return {}
    keys = [key.name for key in fields(settings)]
    given = {} if given is None else given
    if not isinstance(given, dict) or set(given) - set(keys):
        raise InitError(f"images_settings is a table with {', '.join(keys)}")
    absent, wrong = setting_problems(settings, given)
    if absent:
        raise InitError(
            f"images is {name}, whose settings (images_settings, or the --images-<setting> flags) "
            f"lack {described(absent)}"
        )
    if wrong:
        raise InitError(
            f"images_settings.{wrong[0].name} ({wrong[0].metadata['what']}) is a non-empty string"
        )
    return {key: given[key] for key in keys if given.get(key) is not None}


def _config_toml(
    folders: dict[str, str],
    states: dict[str, str],
    page_type: str,
    language: str,
    formats: list[str],
    post_types: dict[str, dict],
    providers: dict[str, str],
    image_settings: dict[str, str],
) -> str:
    lines = [
        "# The configuration of the project, written by `reelforge init`. Fields and allowed",
        "# values: src/reelforge/config.py of the engine. Paths are relative to this file.",
        "",
        "[folders]",
        *(f"{key} = {_q(value)}" for key, value in folders.items()),
        "",
        "[states]",
        *(f"{key} = {_q(value)}" for key, value in states.items()),
        "",
        "[page]",
        f"type = {_q(page_type)}",
        f"language = {_q(language)}",
        f"formats = {_q(formats)}",
    ]
    for name, post_type in post_types.items():
        lines += ["", f"[post_types.{name}]", f"model = {_q(post_type['model'])}"]
        if "facts_command" in post_type:
            lines.append(f"facts_command = {_q(post_type['facts_command'])}")
    lines += ["", "[providers]", *(f"{kind} = {_q(name)}" for kind, name in providers.items())]
    if image_settings:
        lines += ["", f"[images.{providers['images']}]"]
        lines += [f"{key} = {_q(value)}" for key, value in image_settings.items()]
    return "\n".join(lines) + "\n"


def _copied_brand(root: Path, answers: dict, folder: str) -> tuple[dict[str, Path], str, list[str]]:
    """The files of the brand pack of `brand_from`, copied into `folder`, and its brand.toml with
    the paths moved there (and the name, if answered)."""
    if given := [key for key in BRAND_ANSWERS if key in answers]:
        raise InitError(
            f"with brand_from the brand pack comes from that folder: drop {', '.join(given)} "
            "(only name can change)"
        )
    source = (root / answers["brand_from"]).resolve()
    if not (source / brand.FILE).is_file():
        raise InitError(f"brand_from is {source}, a folder without {brand.FILE}")
    toml = (source / brand.FILE).read_text().replace(f'"{source.name}/', f'"{folder}/')
    if name := answers.get("name"):
        toml = _renamed(toml, name, source / brand.FILE)
    copied = {
        f"{folder}/{path.relative_to(source).as_posix()}": path
        for path in sorted(source.rglob("*"))
        if path.is_file() and path.name != brand.FILE and "__pycache__" not in path.parts
    }
    return copied, toml, []


def _renamed(toml: str, name: str, file: Path) -> str:
    """brand.toml with `name` in place of the name of its [identity] table."""
    lines = toml.splitlines(keepends=True)
    table = None
    for n, line in enumerate(lines):
        if line.startswith("["):
            table = line.strip()
        elif table == "[identity]" and re.match(r"name\s*=", line):
            lines[n] = f"name = {_q(name)}\n"
            return "".join(lines)
    raise InitError(f"{file} has no name in [identity] to replace")


def _skeleton(
    root: Path, answers: dict, folder: str, language: str
) -> tuple[dict[str, str], list[str]]:
    """brand.toml and the files it names, from the answers; what is still to provide goes in the
    to-do lines."""
    name = answers.get("name")
    if not isinstance(name, str) or not name.strip():
        raise InitError("name is the brand name, the one in the brand slot of every block")
    files: dict[str, str] = {}
    todo: list[str] = []

    def given(key: str, meaning: str) -> str | None:
        """A file of the answers, relative to the project root, which must exist."""
        value = answers.get(key)
        if value is None:
            return None
        if not isinstance(value, str) or not (root / value).is_file():
            raise InitError(f"{key} is {meaning}, a file that exists (not «{value}»)")
        return _relative(root, root / value)

    mark = given("mark", "the logo, an SVG with its viewBox")
    if mark is None:
        mark = f"{folder}/mark.svg"
        files[mark] = MARK
        todo.append(f"replace the placeholder logo {mark} with yours, an SVG with its viewBox")
    fonts = _fonts(root, answers.get("fonts", {}), folder, todo)
    tokens = given("tokens", "the CSS file of the tokens")
    if tokens is None:
        tokens = f"{folder}/tokens.css"
        files[tokens] = TOKENS.format(
            **_colors(answers.get("colors", {})),
            display=fonts["display"]["family"],
            body=fonts["body"]["family"],
        )
    hashtags = answers.get("hashtags") or [f"#{re.sub(r'[^0-9a-z]', '', name.lower())}"]
    if not isinstance(hashtags, list) or any(
        not isinstance(tag, str) or not HASHTAG.fullmatch(tag) for tag in hashtags
    ):
        raise InitError(f"hashtags is a list of hashtags like «#word», not {hashtags}")
    closing = answers.get("closing") or CLOSING[language]
    emoji = answers.get("emoji", True)
    if not isinstance(emoji, bool):
        raise InitError("emoji is true or false")
    voice = answers.get("voice")
    if voice is not None and (not isinstance(voice, str) or not voice.strip()):
        raise InitError("voice is the voice and tone of the page, a text")
    files[f"{folder}/voice.md"] = VOICE.format(
        voice=voice.strip() if voice else "To write: who the page talks to, and how."
    )
    if not voice:
        todo.append(f"write the voice and tone of the page in {folder}/voice.md")
    presenter = answers.get("presenter", False)
    if not isinstance(presenter, bool):
        raise InitError("presenter is true or false")
    lines = [
        "# The brand pack, written by `reelforge init`. Fields: src/reelforge/brand.py and",
        "# src/reelforge/brand_texts.py of the engine. Paths are relative to the project root,",
        "# except texts.voice, relative to this folder.",
        "",
        "[identity]",
        f"name = {_q(name)}",
        f"mark = {_q(mark)}",
        "",
        "[style]",
        f"tokens = {_q(tokens)}",
    ]
    for role in FONT_ROLES:
        font = fonts[role]
        lines += [
            "",
            f"[style.fonts.{role}]",
            f"family = {_q(font['family'])}",
            f"file = {_q(font['file'])}",
            f"weight = {_q(font['weight'])}",
        ]
    if presenter:
        poses = f"{folder}/presenter"
        lines += [
            "",
            "[presenter]",
            f"folder = {_q(poses)}",
            'base_outfit = "base"',
            f"poses = {_q(list(POSES))}",
            "",
            "[presenter.roles]",
            *(f"{role} = {_q(pose)}" for role, pose in ROLES.items()),
        ]
        todo.append(
            f"draw the presenter with the init-presenter skill: one PNG per pose in {poses}/base/ "
            f"({', '.join(POSES)})"
        )
    else:
        todo.append("no presenter: add one later with the init-presenter skill")
    lines += [
        "",
        "[texts]",
        f"hashtags = {_q(hashtags)}",
        f"closing = {_q(closing)}",
        f"emoji = {'true' if emoji else 'false'}",
        "avoid = []",
        'voice = "voice.md"',
        "",
        "# The project files the skills of the plugin read (`reelforge info --json`), relative to",
        "# the project root. All optional; voice defaults to texts.voice.",
        "[knowledge]",
        *(
            line
            for key, meaning in KNOWLEDGE.items()
            for line in (f"# {key}: {meaning}", f"# {key} = {_q(_knowledge_path(folder, key))}")
        ),
    ]
    files[f"{folder}/{brand.FILE}"] = "\n".join(lines) + "\n"
    return files, todo


# The knowledge keys the skeleton suggests at another path than knowledge/<key>.md.
KNOWLEDGE_PATHS = {
    "image_library": "images",
    "meme_library": "memes",
    "speech_voice": "knowledge/speech-voice.toml",
}


def _knowledge_path(folder: str, key: str) -> str:
    """Where the skeleton suggests the knowledge file `key`: a folder for the image libraries,
    the TOML of the voice settings, otherwise knowledge/<key>.md."""
    return f"{folder}/{KNOWLEDGE_PATHS.get(key, f'knowledge/{key}.md')}"


def _fonts(root: Path, answered: object, folder: str, todo: list[str]) -> dict[str, dict]:
    if not isinstance(answered, dict) or set(answered) - set(FONT_ROLES):
        raise InitError(f"fonts is a table with {' and '.join(FONT_ROLES)}")
    fonts = {}
    for role in FONT_ROLES:
        font = {**FONTS[role], **(answered.get(role) or {})}
        if set(font) - {"family", "file", "weight"} or not all(
            isinstance(value, str) and value.strip() for value in font.values()
        ):
            raise InitError(f"fonts.{role} is a table with family, file and weight, strings")
        if "file" in (answered.get(role) or {}):
            if not (root / font["file"]).is_file():
                raise InitError(
                    f"fonts.{role}.file is a woff2 file that exists, not «{font['file']}»"
                )
            font["file"] = _relative(root, root / font["file"])
        else:
            font["file"] = f"{folder}/{font['file']}"
            todo.append(f"put the {role} font, a woff2, at {font['file']}")
        fonts[role] = font
    return fonts


def _colors(answered: object) -> dict[str, str]:
    if not isinstance(answered, dict) or set(answered) - {*COLORS, "brand"}:
        raise InitError(f"colors is a table with {', '.join(COLORS)} and brand")
    colors = COLORS | answered
    colors.setdefault("brand", colors["accent"])
    for key, value in colors.items():
        if not isinstance(value, str) or not COLOR.fullmatch(value):
            raise InitError(f"colors.{key} is a hex colour like «#1d1b18», not «{value}»")
    return colors


def _relative(root: Path, path: Path) -> str:
    """`path` relative to the project root if it is inside, otherwise absolute."""
    path = path.resolve()
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)


def _q(value: object) -> str:
    """A TOML value: JSON strings and lists of strings are valid TOML."""
    return json.dumps(value, ensure_ascii=False)
