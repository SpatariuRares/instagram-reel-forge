"""The brand pack: brand.toml in the brand folder (`folders.brand` of reelforge.toml) says
everything that belongs to the brand in the projects. Paths are relative to the project root, the
folder of reelforge.toml: a project can point them at the tokens and fonts of its website, so site
and page stay aligned. If the file or a field is missing the engine stops with `BrandError`.

    [identity]
    name = "Forgia"                      # the name in the brand slot of every block
    mark = "brand/mark.svg"              # optional: the logo, an SVG with its viewBox; without,
                                         # the brand slot shows the name only

    [style]
    tokens = "brand/tokens.css"          # the CSS variables of colours and texts
    sfx = "brand/audio/sfx"              # optional: project effects, no engine fallback
    music = "brand/audio/music"          # optional: project MP3 tracks of the reel

    [style.sfx_roles]                    # optional, filenames relative to style.sfx
    sticker = "my-chime.wav"             # built-in roles: sticker, name, pose, cut
    cut = "my-transition.wav"            # absent roles produce no sound

    [style.fonts.display]                # the titles; [style.fonts.body] for the text
    family = "Mona Sans Variable"
    file = "node_modules/…/mona-sans-latin-wdth-normal.woff2"
    weight = "200 900"                   # a range for a variable font
    stretch = "75% 125%"                 # optional

    [presenter]                          # optional: without, the blocks remove her
    folder = "brand/presenter"           # one folder per outfit
    base_outfit = "base"
    poses = ["present", "hello", …]      # in the order of the character sheet
    expressions = [["angry", …], …]      # one list per expression sheet

    [presenter.roles]                    # the pose a block asks for by role
    greet = "hello"
    celebrate = "cheer"

    [presenter.talking]                  # optional: the talking poses of each outfit, each
    base = ["explain", "point"]          # with its mouth-fit-<pose>.json (`reelforge mouths`;
                                         # `reelforge eyelids` adds the eyelids: she blinks)

    [blocks]                             # optional: the brand pack blocks
    folder = "brand/blocks"              # one folder per block, like reelforge/blocks/

    [models]                             # optional: the brand pack models
    folder = "brand/models"              # one file per model, with MODEL
    default = "card"                     # the model of a post without `format` in copy.json
    closing = "closing"                  # the block that closes an explainer
    examples = "brand/examples"          # optional: one example post per model, in
                                         # <examples>/<model>/, for the preview and the reference

    [cover]                              # optional: the background art of the covers
    art = "package.module"               # a module with art(project, post, cf, content)

    [facts]                              # optional: the extra fields of the facts, with their type
    places = "strings"                   # string, strings, boolean, points or mapping

    [knowledge]                          # optional: the project files the skills read
    lessons = "content/lessons.md"       # a key, a file or folder relative to the project root
    swipe = "content/swipe.md"           # (KNOWLEDGE lists the known keys; others are allowed)

    [[assets.required]]                  # optional: an asset the template needs, checked by
    file = "brand/assets/logo.png"       # check, fill and render before the render; one table
    blocks = ["cover"]                   # per file, `blocks` the block kinds of the carousel
                                         # slides that show it (every slide without)

    [layouts.point]                      # optional: the layout variants of a block, each with the
    number = { needs = ["value"] }       # slide fields it needs; a slide picks one with `layout`
    split = {}                           # and the fill writes it as data-layout for the CSS

    [variety]                            # optional: how varied a carousel must be
    compositions = 3                     # at least 3 different slide compositions (block and
                                         # layout) among the slides, checked before the render

    [three]                              # optional: the Three.js models the scene3d slides
    folder = "brand/three"               # place by id; the table and the catalog are described
    library = "brand/three/three.module.min.js"  # in reelforge/three/__init__.py

    [preset]                             # optional: the Page Type Preset fields to override
    model = "card"                       # a field of page_types.OVERRIDABLE; a list replaces the
    critiques = ["copywriter", "director"]  # whole engine list

The `[preset]` table tunes the Page Type Preset of `[page] type` to the account: each field it
sets replaces the engine one, and the others keep the engine value. It is read with
reelforge.toml (config.py), so `reelforge info --json` gives the merged preset as `page.preset`;
a field it cannot override (the description and the post type, read only by init), or a value of
the wrong kind, stops every command with one line naming it.

The `[knowledge]` table is the calibration of the skills of the plugin: what belongs to the
project (the lessons from its numbers, the hooks to try, the niche, the voice of the presenter)
lives in project files, and a skill finds them through `reelforge info --json`, never at a
fixed path. The engine does not read them: a declared file that does not exist is reported by
`reelforge info`, not refused here. `voice`, if not declared, is the voice file of `[texts]`.

The blocks and the models of the brand pack have the same contract as the engine ones: a block is
a folder with its name, with `BLOCK` in __init__.py (blocks.Block) and its parts; a model is a
Python file with `MODEL` (models.Model). The catalog loads them from here (blocks.catalog_of,
models.all_models). The module of `cover.art` writes the cover art into the project the Renderer
stages (for HyperFrames art.svg, the shape, and cover.css, its measures, as
hyperframes.staged_sources says): without it, the covers have no art.
"""

import html
import importlib
import json
import re
import sys
import textwrap
import tomllib
import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from types import MappingProxyType

from . import config, three
from .config import ConfigError
from .facts import CORE, FIELD_TYPES

FILE = config.BRAND_FILE
# The two fonts of the models: the titles (`.display`) and the text.
FONT_ROLES = ("display", "body")
# The known keys of [knowledge], with what the skills expect in the file. Others are allowed: a
# skill may document its own.
KNOWLEDGE = {
    "voice": "voice and tone of the page (defaults to texts.voice)",
    "lessons": "what worked and what did not, from the numbers of the published posts",
    "swipe": "the hooks that work now in the niche, to try",
    "niche": "the niche: who the page talks to, the field and its roles",
    "hook_examples": "examples of good and bad hooks of the page",
    "image_library": "the folder of the approved images, reusable across posts",
    "presenter_character": "who the presenter is: look, character, how she speaks",
    "prepare_post": "the project's rules for the post flow: sources, model fields, next steps",
    "copy_rules": "the project's rules on texts: what a post never says, what a type must hold",
    "calendar": "the publishing order of the posts, to find the neighbours of a post",
    "images": "the project's rules for images: where they may appear, how they are saved",
    "meme_library": "the folder of the approved memes (defaults to image_library)",
    "presenter_guide": "the presenter's outfits, poses and expressions, and when to use each",
    "presenter_prompts": "prompts of the presenter's outfit, expression, mouth and eyelid sheets",
    "reel_taste": "the page's decisions on how its reels look: presenter, camera, cuts",
    "reel_calibration": "reference reels already judged, with why they pass or must be redone",
    "direction_decisions": "the direction proposals the user accepted or rejected, and why",
    "accounts": "the accounts watched for the swipe file, with the date of the last study",
    "speech_voice": "the presenter's synthetic voice settings, TOML (speech-voice.toml)",
    "speech_notes": "notes on the spoken voice: respellings, names kept on screen",
    "speech_bench": "the test sentences for a new speech model, one per line with a code",
}
# A key of [knowledge]: letters, digits and «_», like a TOML bare key without «-».
KNOWLEDGE_KEY = re.compile(r"[a-z][a-z0-9_]*")
# The mark of an SVG: its viewBox and what it has inside.
SVG = re.compile(r"<svg\b[^>]*?\bviewBox=\"([^\"]+)\"[^>]*>(.*)</svg>", re.DOTALL)
# An <svg> that only shows the logo: its `<use href="#mark">`, with at most a <title> or <desc>;
# alone on its line, the whole line goes.
_ASIDE = r"(?:\s|<title\b[^>]*>[^<]*</title>|<desc\b[^>]*>[^<]*</desc>)*"
_LOGO_SVG = rf"<svg\b[^>]*>{_ASIDE}<use\b[^>]*\bhref=\"#mark\"[^>]*(?:/>|>\s*</use>){_ASIDE}</svg>"
LOGO_SVG = re.compile(rf"^[ \t]*{_LOGO_SVG}[ \t]*\n|{_LOGO_SVG}", re.M)
# The hidden <svg> of a page that holds <symbol id="mark"> (the `<!-- brand symbol -->` the engine
# fills), with the comment above it.
SYMBOL_SVG = re.compile(
    r"^[ \t]*(?:<!--[^\n]*-->\n[ \t]*)?<svg\b[^>]*>\n[ \t]*<!-- brand symbol -->\n[ \t]*</svg>\n",
    re.M,
)


# The fit file of a talking pose in its outfit folder, written by `reelforge mouths`.
MOUTH_FIT = "mouth-fit-{pose}.json"


class BrandError(ConfigError):
    """The brand pack is missing, unreadable or lacks a field: the message says which."""


@dataclass(frozen=True)
class Font:
    role: str
    family: str
    file: Path
    weight: str
    stretch: str | None = None

    @property
    def face(self) -> str:
        """Deprecated: the @font-face rule of the font, now written by the Renderer
        (hyperframes.font_faces). Removed in REMOVED_IN."""
        from .hyperframes import font_faces

        deprecated("Font.face", "the Renderer's own font faces (hyperframes.font_faces)")
        return "".join(font_faces(_Fonts((self,))))


@dataclass(frozen=True)
class _Fonts:
    """A brand pack seen only through its fonts, for the deprecated Font.face."""

    fonts: tuple[Font, ...]


# The old names of brand pack blocks, aliases that stay for one minor version (as ADR-0001 kept
# the old API names), and the version that removes them.
REMOVED_IN = "0.5.0"


def deprecated(name: str, replacement: str) -> None:
    """Warns that the old name `name` is deprecated, naming its `replacement`."""
    warnings.warn(
        f"reelforge {name} is deprecated and will be removed in {REMOVED_IN}: use {replacement}",
        DeprecationWarning,
        stacklevel=3,
    )


@dataclass(frozen=True)
class Presenter:
    """The presenter: one folder per outfit, one PNG per pose or expression."""

    folder: Path
    base_outfit: str
    poses: tuple[str, ...]
    expression_sheets: tuple[tuple[str, ...], ...]
    roles: Mapping[str, str]
    # The talking poses of each outfit ([presenter.talking]): those with mouths to lip sync.
    talking: Mapping[str, tuple[str, ...]] = MappingProxyType({})

    @property
    def expressions(self) -> tuple[str, ...]:
        return tuple(name for sheet in self.expression_sheets for name in sheet)

    def fit_file(self, outfit: str, pose: str) -> Path:
        """The fit file of a talking pose: where its mouth patches go on the pose."""
        return self.folder / outfit / MOUTH_FIT.format(pose=pose)


@dataclass(frozen=True)
class RequiredAsset:
    """A file the template of the brand pack needs, and the block kinds of the slides that show
    it (empty: every slide)."""

    file: Path
    blocks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Brand:
    folder: Path
    name: str
    # The logo, an SVG with its viewBox; without, the brand slot shows the name only.
    mark: Path | None
    tokens: Path
    fonts: tuple[Font, ...]
    sfx: Path | None
    music: Path | None = None
    presenter: Presenter | None = None
    # The blocks and the models of the brand pack: their folders, the model of a post that
    # does not pick one and the block that closes an explainer.
    blocks: Path | None = None
    models: Path | None = None
    default_model: str | None = None
    closing: str | None = None
    # One example post per brand pack model, in <examples>/<model>/ (render.preview).
    examples: Path | None = None
    # The background art of the covers: art(project, post, cf, content) writes it into the
    # project (hyperframes.staged_sources).
    art: Callable[[Path, dict, str, Path], None] | None = None
    # The extra fields of the facts its blocks and models read, with their type (facts.py).
    facts: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    # The project files the skills read ([knowledge]), by key, resolved from the project root.
    knowledge: Mapping[str, Path] = field(default_factory=lambda: MappingProxyType({}))
    sfx_roles: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    # The assets its template needs ([[assets.required]]), checked slide by slide before a render
    # (assets_check.py).
    required_assets: tuple[RequiredAsset, ...] = ()
    # The layout variants of each block ([layouts.<block>]), by block and name, each with the
    # contents (slide fields) it needs: a slide picks one with `layout` (blocks.layout_problems).
    layouts: Mapping[str, Mapping[str, tuple[str, ...]]] = field(
        default_factory=lambda: MappingProxyType({})
    )
    # The fewest different compositions (block and layout) the slides of a carousel use
    # ([variety] compositions), or None: no rule.
    min_compositions: int | None = None
    # The Three.js models ([three]), or None: the scene3d block cannot be used.
    three: three.Three | None = None

    @property
    def header(self) -> str:
        """The brand slot of a block: the logo, if the brand pack has one, and the name."""
        return self.unmarked(
            '<div class="brand"><svg class="mark" aria-hidden="true"><use href="#mark" /></svg>'
            f'<span class="display">{html.escape(self.name, quote=False)}</span></div>'
        )

    def unmarked(self, source: str) -> str:
        """A block or a page as it is, or, without a mark, without what shows the logo: every
        <svg> that only uses #mark and the hidden <svg> that would hold its symbol."""
        if self.mark is not None:
            return source
        return SYMBOL_SVG.sub("", LOGO_SVG.sub("", source), count=1)

    @property
    def symbol(self) -> str:
        """The logo as <symbol id="mark">, drawn once per page and used by the blocks; nothing
        without a mark."""
        if self.mark is None:
            return ""
        try:
            found = SVG.search(self.mark.read_text())
        except OSError as error:
            raise BrandError(f"{self.mark}: cannot be read ({error.strerror or error})") from error
        if not found:
            raise BrandError(f"{self.mark}: the mark is an SVG with its viewBox")
        inner = textwrap.dedent(found[2].strip("\n")).strip()
        return (
            f'<symbol id="mark" viewBox="{found[1]}">\n{textwrap.indent(inner, "  ")}\n</symbol>\n'
        )

    @property
    def font_faces(self) -> str:
        """Deprecated: the @font-face rules of the fonts, now written by the Renderer
        (hyperframes.font_faces). Removed in REMOVED_IN."""
        from .hyperframes import font_faces

        deprecated("Brand.font_faces", "the Renderer's own font faces (hyperframes.font_faces)")
        return font_faces(self)

    @property
    def font_stacks(self) -> str:
        """The font stacks of the models, with only the loaded files: the renderer does not have
        the system fallbacks of the tokens."""
        stacks = "".join(
            f"  --font-{font.role}: '{font.family}', sans-serif;\n" for font in self.fonts
        )
        return ":root {\n" + stacks + "}\n"


def load(folder: Path, root: Path) -> Brand:
    """The brand pack of the folder `folder`, with paths relative to the root `root`."""
    file = folder / FILE
    try:
        data = tomllib.loads(file.read_text())
    except FileNotFoundError as error:
        raise BrandError(
            f"{file} is missing: the brand pack gives name, tokens and fonts, and optionally a mark"
        ) from error
    except OSError as error:
        raise BrandError(f"{file}: cannot be read ({error.strerror or error})") from error
    except tomllib.TOMLDecodeError as error:
        raise BrandError(f"{file}: not valid TOML ({error})") from error

    def table(*keys: str) -> dict | None:
        found = data
        for key in keys:
            found = found.get(key) if isinstance(found, dict) else None
        return found if isinstance(found, dict) else None

    def text(where: tuple[str, ...], key: str, meaning: str) -> str:
        value = (table(*where) or {}).get(key)
        if not isinstance(value, str) or not value.strip():
            raise BrandError(f"{file}: {'.'.join((*where, key))} is missing ({meaning}), a string")
        return value

    def path(where: tuple[str, ...], key: str, meaning: str) -> Path:
        return root / text(where, key, meaning)

    def optional(where: tuple[str, ...], key: str) -> str | None:
        value = (table(*where) or {}).get(key)
        return value if isinstance(value, str) and value.strip() else None

    def folder_of(name: str) -> Path | None:
        """The folder of [blocks] or [models], if the brand pack has one."""
        if table(name) is None:
            return None
        return path((name,), "folder", f"the folder of the {name} of the brand pack")

    def optional_path(where: tuple[str, ...], key: str) -> Path | None:
        found = optional(where, key)
        return root / found if found else None

    fonts = tuple(
        Font(
            role=role,
            family=text(("style", "fonts", role), "family", "the font family"),
            file=path(("style", "fonts", role), "file", "the woff2 file of the font"),
            weight=text(("style", "fonts", role), "weight", "the font weights"),
            stretch=optional(("style", "fonts", role), "stretch"),
        )
        for role in FONT_ROLES
    )
    if optional(("style",), "sfx") and "sfx_roles" not in (table("style") or {}):
        print(
            f"{file}: built-in effects are omitted until explicit [style.sfx_roles] entries "
            "map roles to your files; add an empty [style.sfx_roles] table to opt out",
            file=sys.stderr,
        )
    return Brand(
        folder=folder,
        name=text(("identity",), "name", "the brand name"),
        mark=optional_path(("identity",), "mark"),
        tokens=path(("style",), "tokens", "the file of the CSS tokens"),
        fonts=fonts,
        sfx=optional_path(("style",), "sfx"),
        music=optional_path(("style",), "music"),
        sfx_roles=_sfx_roles(
            file, (table("style") or {}).get("sfx_roles", {}), optional_path(("style",), "sfx")
        ),
        presenter=_presenter(file, table("presenter"), root),
        blocks=folder_of("blocks"),
        models=folder_of("models"),
        default_model=optional(("models",), "default"),
        closing=optional(("models",), "closing"),
        examples=optional_path(("models",), "examples"),
        art=_art(file, optional(("cover",), "art")),
        facts=_facts(file, table("facts") or {}),
        knowledge=_knowledge(file, data.get("knowledge", {}), root),
        required_assets=_required_assets(file, data.get("assets"), root),
        layouts=_layouts(file, data.get("layouts")),
        min_compositions=_variety(file, data.get("variety")),
        three=_three(file, data.get("three"), root),
    )


def _variety(file: Path, data: object) -> int | None:
    """The [variety] table of brand.toml `file`: `compositions`, a whole number from 2."""
    if data is None:
        return None
    if not isinstance(data, dict) or set(data) != {"compositions"}:
        raise BrandError(
            f"{file}: variety is a table with only compositions, e.g. compositions = 3"
        )
    found = data["compositions"]
    if isinstance(found, bool) or not isinstance(found, int) or found < 2:
        raise BrandError(f"{file}: variety.compositions is a whole number from 2")
    return found


# The name of a layout variant: it becomes the data-layout attribute the brand pack's CSS selects.
LAYOUT_NAME = re.compile(r"[a-z][a-z0-9-]*")


def _three(file: Path, data: object, root: Path) -> three.Three | None:
    """The [three] table of brand.toml `file` (reelforge.three), as a BrandError if it fails."""
    try:
        return three.load(file, data, root)
    except three.ThreeError as error:
        raise BrandError(str(error)) from error


def _layouts(file: Path, data: object) -> Mapping[str, Mapping[str, tuple[str, ...]]]:
    """The [layouts.<block>] tables of brand.toml `file`: per block, its variants by name, each an
    inline table with the optional `needs`, the slide fields it needs."""
    if data is None:
        return MappingProxyType({})
    shape = "a table per block ([layouts.<block>]) with one table per variant"
    if not isinstance(data, dict):
        raise BrandError(f"{file}: layouts is {shape}")
    found: dict[str, Mapping[str, tuple[str, ...]]] = {}
    for block, variants in data.items():
        if not isinstance(variants, dict):
            raise BrandError(f"{file}: layouts.{block} is {shape}")
        declared: dict[str, tuple[str, ...]] = {}
        for name, variant in variants.items():
            where = f"layouts.{block}.{name}"
            if not LAYOUT_NAME.fullmatch(name):
                raise BrandError(
                    f"{file}: {where}: a layout name is lowercase letters, digits and hyphens"
                )
            if not isinstance(variant, dict):
                raise BrandError(f'{file}: {where} is a table, {{}} or {{ needs = ["value"] }}')
            if unknown := sorted(set(variant) - {"needs"}):
                raise BrandError(f"{file}: {where}.{unknown[0]} is not a field: it is needs")
            needs = variant.get("needs", [])
            if not isinstance(needs, list) or not all(
                isinstance(need, str) and need.strip() for need in needs
            ):
                raise BrandError(f"{file}: {where}.needs is a list of slide fields")
            declared[name] = tuple(needs)
        found[block] = MappingProxyType(declared)
    return MappingProxyType(found)


def _required_assets(file: Path, data: object, root: Path) -> tuple[RequiredAsset, ...]:
    """The [[assets.required]] tables of brand.toml `file`, with the paths from `root`."""
    if data is None:
        return ()
    if not isinstance(data, dict) or set(data) - {"required"}:
        raise BrandError(f"{file}: assets is a table with only `required`, a list of tables")
    tables = data.get("required", [])
    if not isinstance(tables, list) or not all(isinstance(table, dict) for table in tables):
        raise BrandError(f"{file}: assets.required is a list of tables ([[assets.required]])")
    found = []
    for n, table in enumerate(tables):
        where = f"{file}: assets.required[{n}]"
        if unknown := sorted(set(table) - {"file", "blocks"}):
            raise BrandError(f"{where}.{unknown[0]} is not a field: they are file and blocks")
        name = table.get("file")
        if not isinstance(name, str) or not name.strip():
            raise BrandError(
                f"{where}.file is missing, the path of the asset from the project root"
            )
        blocks = table.get("blocks", [])
        if not isinstance(blocks, list) or not all(
            isinstance(block, str) and block.strip() for block in blocks
        ):
            raise BrandError(f"{where}.blocks is a list of block names (every slide without)")
        found.append(RequiredAsset(root / name, tuple(blocks)))
    return tuple(found)


def _knowledge(file: Path, data: object, root: Path) -> Mapping[str, Path]:
    """The files of [knowledge], by key, relative to the project root: whether they exist is
    for `reelforge info` to say."""
    if not isinstance(data, dict):
        raise BrandError(f"{file}: knowledge is a table of key = file, relative to the project")
    found = {}
    for key, value in data.items():
        if not KNOWLEDGE_KEY.fullmatch(key):
            raise BrandError(
                f"{file}: knowledge.{key} is not a key: lowercase letters, digits and «_»"
            )
        if not isinstance(value, str) or not value.strip():
            raise BrandError(
                f"{file}: knowledge.{key} is a file or folder relative to the project root, a "
                "non-empty string"
            )
        found[key] = root / value
    return MappingProxyType(found)


def import_failure(name: str, error: ImportError) -> str:
    """The message for the brand pack module `name` that `error` kept from importing, for the error
    of the key that names it ([cover] art, [texts] rules): the original error, the folders searched
    (sys.path, the python_path ones first; its empty entry is the current folder) and where a
    module of the project goes."""
    searched = ", ".join(folder or "the current folder" for folder in sys.path)
    return (
        f"«{name}», a module that cannot be imported ({error}); folders searched: {searched}; a "
        "module of the project goes in a folder listed in python_path of reelforge.toml"
    )


def _art(file: Path, name: str | None) -> Callable | None:
    """The `art` function of the [cover] module, if the brand pack has one."""
    if name is None:
        return None
    try:
        module = importlib.import_module(name)
    except ImportError as error:
        raise BrandError(f"{file}: cover.art is {import_failure(name, error)}") from error
    if not callable(getattr(module, "art", None)):
        raise BrandError(f"{file}: cover.art is «{name}», a module without art()")
    return module.art


def _facts(file: Path, data: dict) -> Mapping[str, str]:
    """The extra fields of the facts of [facts], with their type: never one of the core."""
    for name, kind in data.items():
        if name in CORE:
            raise BrandError(f"{file}: facts.{name} belongs to the core of the facts, not declared")
        if not isinstance(kind, str) or kind not in FIELD_TYPES:
            raise BrandError(
                f"{file}: facts.{name} is «{kind}», but the types are {', '.join(FIELD_TYPES)}"
            )
    return MappingProxyType(dict(data))


def _presenter(file: Path, data: dict | None, root: Path) -> Presenter | None:
    """The presenter of [presenter], if the brand pack has one."""
    if data is None:
        return None

    def names(key: str, value: object) -> tuple[str, ...]:
        if (
            not isinstance(value, list)
            or not value
            or not all(isinstance(name, str) and name for name in value)
        ):
            raise BrandError(f"{file}: presenter.{key} is a list of names")
        return tuple(value)

    for key in ("folder", "base_outfit"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise BrandError(f"{file}: presenter.{key} is missing, a string")
    poses = names("poses", data.get("poses"))
    sheets = data.get("expressions", [])
    if not isinstance(sheets, list):
        raise BrandError(f"{file}: presenter.expressions is a list of sheets")
    expression_sheets = tuple(names("expressions", sheet) for sheet in sheets)
    roles = data.get("roles", {})
    if not isinstance(roles, dict):
        raise BrandError(f"{file}: presenter.roles is a table role = pose")
    for role, pose in roles.items():
        if pose not in poses:
            raise BrandError(
                f"{file}: presenter.roles.{role} is «{pose}», which is not among presenter.poses"
            )
    talking = data.get("talking", {})
    if not isinstance(talking, dict):
        raise BrandError(f"{file}: presenter.talking is a table outfit = [pose, …]")
    found = Presenter(
        folder=root / data["folder"],
        base_outfit=data["base_outfit"],
        poses=poses,
        expression_sheets=expression_sheets,
        roles=MappingProxyType(dict(roles)),
        talking=MappingProxyType(
            {outfit: names(f"talking.{outfit}", value) for outfit, value in talking.items()}
        ),
    )
    for outfit, chosen in found.talking.items():
        for pose in chosen:
            if pose not in poses:
                raise BrandError(
                    f"{file}: presenter.talking.{outfit} is «{pose}», which is not among "
                    "presenter.poses"
                )
            fit = found.fit_file(outfit, pose)
            if not fit.is_file():
                raise BrandError(
                    f"{file}: presenter.talking.{outfit}: «{pose}» has no fit file "
                    f"{fit} (cut its mouths with `reelforge mouths`)"
                )
            if not _has_mouths(fit):  # `reelforge eyelids` alone writes a fit without them
                raise BrandError(
                    f"{file}: presenter.talking.{outfit}: «{pose}» has no mouths in {fit} "
                    "(cut them with `reelforge mouths`)"
                )
    return found


def _has_mouths(fit: Path) -> bool:
    """Whether the fit file of a talking pose has its mouth patches (a non-empty `mouths`)."""
    try:
        mouths = json.loads(fit.read_text()).get("mouths")
    except OSError, ValueError, AttributeError:
        return False
    return isinstance(mouths, dict) and bool(mouths)


@cache
def current() -> Brand:
    """The brand pack of the project of the current folder, read once per process."""
    project = config.project()
    return load(project.brand, project.root)


def _sfx_roles(file: Path, data: object, folder: Path | None) -> Mapping[str, str]:
    """Optional effect roles name project files relative to style.sfx, never engine assets."""
    if not isinstance(data, dict):
        raise BrandError(f"{file}: style.sfx_roles must be a table of role = file")
    found = {}
    for role, value in data.items():
        if not isinstance(value, str) or not value.strip():
            raise BrandError(f"{file}: style.sfx_roles.{role} must name a file in style.sfx")
        path = Path(value)
        if (
            folder is None
            or path.is_absolute()
            or not (folder / path).resolve().is_relative_to(folder.resolve())
        ):
            raise BrandError(f"{file}: style.sfx_roles.{role} must name a file in style.sfx")
        if not (folder / path).is_file():
            raise BrandError(f"{file}: style.sfx_roles.{role}: missing file {folder / path}")
        found[role] = path.as_posix()
    return MappingProxyType(found)
