"""The catalog of the blocks of a post: one folder per block, with, in __init__.py, its rules and
measures (BLOCK) and, in a folder per Renderer named after it (`hyperframes/`), its templates for
that Renderer: the carousel (carousel.html, carousel.css) and the reel (reel.html, reel.css,
reel.js, and reel.json for how HyperFrames mixes its sounds). The page and the rules shared by all
the blocks of a format live in reelforge/formats/, also in a folder per Renderer. Adding a block
is adding a folder.

The catalog (CATALOG) has the engine blocks, in this folder, and the brand pack blocks
(`[blocks]` of brand.toml), with the same contract: one folder per block, with `BLOCK` in
__init__.py importing from here (`from blocks import Block`). A brand pack block cannot have the
name of an engine block. A brand pack block in an older layout stops every command with one line
that says what to change: its templates still next to __init__.py (they move into the folder of
the Renderer, with no fallback), its sounds as a function, or what its Renderer asks of it
(Renderer.block_problem).

In the HTML fragments the texts are sample ones: the engine writes the post's texts in the places
marked by a comment (<!-- tag -->…<!-- /tag -->) and in the elements with data-var-text, the
composition variables. A fixed text of the engine is a `{{text:<key>}}` placeholder, written in
the project's content language (language.py). The root element has data-block with the block name,
which binds its CSS (the engine puts it inside :where([data-block="…"])) and its reel.js
(blocks.<name>) to the block. The sounds of a block are data of its BLOCK (`sounds`, each a
Sound), never tags of its fragments: the Scene Plan times them and the Renderer writes them.

What belongs to the brand comes from the brand pack (reelforge/brand.py), never from the
fragments: the brand slot at the top is `<!-- brand -->` (or the older `<!-- marchio -->`), which
the engine fills with logo and name; the logo elsewhere is `<use href="#mark" />` alone in its
`<svg>`, which the engine removes when the brand pack has no mark; the presenter
is `assets/presenter/<role>.png`, with the pose the brand pack gives that role, and without a
presenter in the brand pack the element that shows her is removed.
"""

import html
import importlib
import importlib.util
import re
import sys
import zlib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path, PurePath
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from reelforge import brand
from reelforge.language import localized, text
from reelforge.texts import MAX_WORDS, too_long, unknown_numbers

if TYPE_CHECKING:
    from reelforge.renderer import Renderer

FOLDER = Path(__file__).parent
FORMATS = ("carousel", "reel")
# The kinds of template of a block in a format, in the folder of each Renderer.
SUFFIXES = ("html", "css", "js", "json")
# The backgrounds of a slide (`theme` in copy.json) and their class in the fragments.
THEME_CLASSES = {
    "lime": "slide--lime",
    "chiaro": "slide--light",
    "nero": "slide--ink",
    "tenue": "slide--soft",
}
THEME = re.compile(r"slide--\w+")
# The root element of a fragment, which names its block.
ROOT = re.compile(r'data-block="[^"]*"')
# The places of the texts of a slide in the fragments.
SLOT = re.compile(
    r"<!-- (tag|title|card|value|label|source|text|question|caption) -->(.*?)<!-- /\1 -->",
    re.DOTALL,
)
# Where the HyperFrames project keeps the illustrations of an explainer, which the templates name.
ILLUSTRATIONS = "assets/illustrations"
# The image of the presenter in the fragments, by role or by pose.
PRESENTER_IMAGE = re.compile(r"assets/presenter/([\w-]+)\.png")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
# An animated image (a GIF or a short MP4), which only the `image` block takes: the stills show its
# first frame (POSTER), the carousel renders its slide as a looping video (LOOP).
ANIMATED_SUFFIXES = (".gif", ".mp4")
POSTER = ".poster.png"
LOOP = ".loop.mp4"
# An image that already has the presenter inside (a meme): the slide does not show her a second
# time.
IMAGE_HAS_PRESENTER = "image_has_presenter"


@dataclass(frozen=True)
class Check:
    """What the checks of a slide need: how to name it in the messages («slide 2 (number)»), the
    research facts by URL, the photos of the post and the slide before, if any."""

    where: str
    research: Mapping[str, str]
    photos: list[str] = field(default_factory=list)
    previous: Mapping | None = None
    # How the messages name a field of the slide that copy.json calls otherwise: the title of the
    # image of a meme is its setup ({"title": "setup"}).
    names: Mapping[str, str] = field(default_factory=dict)

    def name(self, field: str) -> str:
        """The name of the slide's `field` in the messages: the one of copy.json."""
        return self.names.get(field, field)


@dataclass(frozen=True)
class Fill:
    """What writing a slide into its fragment needs: the format, the project it goes into (for
    the photos) and the composed post."""

    format: str
    project: Path
    post: Mapping


def no_problems(slide: dict, check: Check) -> list[str]:
    return []


def is_animated(image: str) -> bool:
    """Whether the image of a slide is animated: a GIF or an MP4."""
    return PurePath(image).suffix.lower() in ANIMATED_SUFFIXES


def shown_image(image: str) -> str:
    """The file a still shows for the image of a slide: the image itself or, if animated, its
    first frame, which the Renderer writes beside it (POSTER)."""
    return image + POSTER if is_animated(image) else image


def image_problems(slide: dict, where: str, *, animated: bool = False) -> list[str]:
    """The rules of the image of a slide (`image`): only the name of a PNG, JPEG or WebP in the
    post folder, where `content.composed` looks for it; the render copies it from there, never
    from elsewhere. With `animated`, a GIF or an MP4 too."""
    image = str(slide["image"])
    if PurePath(image).name != image or image.startswith("."):
        return [f"{where}: «image» is the name of a file in the post folder"]
    suffixes = IMAGE_SUFFIXES + (ANIMATED_SUFFIXES if animated else ())
    if PurePath(image).suffix.lower() not in suffixes:
        if animated:
            return [f"{where}: «image» is a PNG, a JPEG, a WebP, a GIF or an MP4"]
        return [f"{where}: «image» is a PNG, a JPEG or a WebP"]
    return []


def standard_fill(source: str, slide: dict, fill: Fill) -> str:
    """The texts of the slide in their places (a missing `caption` empties its place) and the
    background, if the slide picks one."""
    shown = dict(slide, caption=slide.get("caption", ""))
    if "source" in slide:
        shown["source"] = urlsplit(slide["source"]).hostname.removeprefix("www.")
    source = SLOT.sub(lambda slot: slot_html(slot[1], shown, slot[2]), source)
    return with_theme(source, slide)


def with_theme(source: str, slide: dict) -> str:
    """The background of the slide in place of the sample one, on the root element."""
    if "theme" not in slide:
        return source
    return THEME.sub(THEME_CLASSES[slide["theme"]], source, count=1)


def layout_problems(block: str, slide: dict, where: str) -> list[str]:
    """The rules of the layout a slide picks (`layout`): one of those the brand pack declares for
    its block ([layouts.<block>] of brand.toml), with the contents that layout needs."""
    if "layout" not in slide:
        return []
    declared = brand.current().layouts.get(block)
    if not declared:
        return [f"{where}: the block «{block}» has no layouts in brand.toml ([layouts.{block}])"]
    layout = slide["layout"]
    if not isinstance(layout, str) or layout not in declared:
        return [f"{where}: unknown layout «{layout}», they are {', '.join(declared)}"]
    missing = [need for need in declared[layout] if not slide.get(need)]
    if missing:
        return [f"{where}: the layout «{layout}» needs {', '.join(missing)}"]
    return []


def with_layout(source: str, slide: dict) -> str:
    """The layout of the slide as data-layout on the root element (the one with data-block)."""
    if "layout" not in slide:
        return source
    return ROOT.sub(rf'\g<0> data-layout="{html.escape(slide["layout"])}"', source, count=1)


def slot_html(slot: str, slide: dict, default: str = "") -> str:
    """The text of a place of the fragment; if the slide does not write it (the tag), the sample
    one stays. The card shows the content of the slide: a list, a figure, an illustration or the
    text."""
    if slot != "card":
        return html.escape(str(slide[slot]), quote=False) if slot in slide else default
    if "items" in slide:
        rows = "".join(
            f'<li><span class="bullet">{bullet}</span><span>{html.escape(row, quote=False)}'
            "</span></li>"
            for bullet, row in slide["items"]
        )
        return f'<ul class="card list">{rows}</ul>'
    if "value" in slide:
        source = urlsplit(slide["source"]).hostname.removeprefix("www.")
        return (
            f'<div class="card figure-card"><p class="figure display">'
            f"{html.escape(slide['value'], quote=False)}</p>"
            f'<p class="figure-label">{html.escape(slide["label"], quote=False)}</p>'
            f'<p class="source">{text("source")} {source}</p></div>'
        )
    if "image" in slide:
        caption = slide.get("caption")
        return (
            '<figure class="card illustration-card">'
            f'<img class="illustration" src="{ILLUSTRATIONS}/{html.escape(slide["image"])}" alt="">'
            + (
                f'<figcaption class="illustration-caption">{html.escape(caption, quote=False)}'
                "</figcaption>"
                if caption
                else ""
            )
            + "</figure>"
        )
    if "text" in slide:
        return f'<p class="card">{html.escape(slide["text"], quote=False)}</p>'
    return default


@dataclass(frozen=True)
class Sound:
    """A sound of a block or of a format: its id, its file (in the project), how long it lasts
    and at which volume, in seconds and from 0 to 1, and when it starts, in seconds from the start
    of its owner: its scene, for a block; the reel, for a format and for every sound of the Scene
    Plan. The music fades in and out (`fade_in`, `fade_out`, in seconds). How a Renderer mixes it
    (the HyperFrames track) is in the block's parts for that Renderer (hyperframes.py). An optional
    `role` selects a project effect instead of `src`; the Engine resolves it or omits the cue
    before handing the Scene Plan to the Renderer. A literal `src` is never a role."""

    id: str
    src: str
    seconds: float
    volume: float
    at: float = 0
    fade_in: float | None = None
    fade_out: float | None = None
    # Optional project effect role, resolved to a file before the Renderer receives the plan.
    # Existing explicit src values are never interpreted as roles.
    role: str | None = None


@dataclass(frozen=True)
class Block:
    """A block of the catalog: its rules, its measures and how a slide is written into its
    fragment. Its templates (the HTML, CSS and JS parts, with reel.json, the HyperFrames tracks of
    its sounds) live in the folder with its name, in a folder per Renderer (`templates`)."""

    name: str
    # The background: fixed (`theme`) or, if it is a choice, the first of the preferred ones
    # (`themes`) that differs from the neighbouring slides. A block with neither has the
    # background of its fragment.
    theme: str | None = None
    themes: tuple[str, ...] = ()
    # At most once in the post.
    once: bool = False
    # Can open the post: as the first slide it is the cover, in place of the model's one
    # (models/), and its render knows it from the `cover` field the model adds.
    opens: bool = False
    # The fields the slide must have, and the word limit of its texts.
    fields: tuple[str, ...] = ()
    words: Mapping[str, int] = field(default_factory=lambda: MAX_WORDS)
    # Its own rules, after the shared ones of a slide about a company (standard_problems); or,
    # in `check`, all the rules of the slide, in place of the shared ones.
    problems: Callable[[dict, Check], list[str]] = no_problems
    check: Callable[[dict, Check], list[str]] | None = None
    # How a slide is written into the block's fragment, in the carousel and in the reel.
    fill: Callable[[str, dict, Fill], str] = standard_fill
    # The composition variables the block shows (data-var-text), with the sample values of the
    # fragments: the engine writes the post's ones there. Labels and values may be
    # `{{text:<key>}}` placeholders (language.py).
    variables: tuple[dict, ...] = ()
    # In the reel: the roles of the presenter poses it always uses (presenter.roles of the brand
    # pack: `greet`, `celebrate`, …), how long its scene lasts (from the slide and the composed
    # post), its sounds and, by id, when those that follow the length of the scene play instead
    # of at their offset.
    poses: tuple[str, ...] = ()
    seconds: Callable[[dict, Mapping], float] | None = None
    sounds: tuple[Sound, ...] = ()
    offsets: Callable[[float], Mapping[str, float]] = lambda seconds: {}
    # The folder of its parts: in reelforge/blocks/ for the engine ones, in the brand pack's
    # blocks folder for its own (the catalog sets it).
    folder: Path | None = None

    def __post_init__(self) -> None:
        if self.folder is None:
            object.__setattr__(self, "folder", FOLDER / self.name)

    def templates(self, renderer: str) -> Path:
        """The folder of the block's templates for a Renderer, named after it (`hyperframes`)."""
        return self.folder / renderer

    def formats(self, renderer: str) -> tuple[str, ...]:
        """The formats in which the block has a render for a Renderer: the carousel, the reel or
        both."""
        folder = self.templates(renderer)
        return tuple(format for format in FORMATS if (folder / f"{format}.html").exists())

    def part(self, renderer: str, format: str, suffix: str) -> str:
        """A template of the block for a Renderer in a format (html, css, js or json); empty if
        there is none. The fixed texts of the HTML are in the project's content language."""
        path = self.templates(renderer) / f"{format}.{suffix}"
        if not path.exists():
            return ""
        source = path.read_text()
        if suffix != "html":
            return source
        return localized(brand.current().unmarked(source))

    def problems_of(self, slide: dict, check: Check) -> list[str]:
        """The rules a slide of this block breaks, its layout (`layout`) included."""
        found = self.check(slide, check) if self.check else self.standard_problems(slide, check)
        return found + layout_problems(self.name, slide, check.where)

    def written(self, source: str, slide: dict, fill: Fill) -> str:
        """The fragment `source` with the slide written into it (`fill`) and its layout, if it
        picks one, on the root element."""
        return with_layout(self.fill(source, slide, fill), slide)

    def standard_problems(self, slide: dict, check: Check) -> list[str]:
        """The rules of a slide about a company, then the block's: the fields, the word limit,
        the background, and figures only from the research facts, those of its source if it has
        one."""
        where = check.where
        missing = [name for name in self.fields if not slide.get(name)]
        if missing:
            return [f"{where}: {', '.join(missing)} missing"]
        problems = too_long(slide, where, self.words)
        theme = slide.get("theme")
        if theme is not None and theme not in THEME_CLASSES:
            problems.append(
                f"{where}: unknown background «{theme}», they are {', '.join(THEME_CLASSES)}"
            )
        if self.theme and theme not in (None, self.theme):
            problems.append(f"{where}: the background is always «{self.theme}»")
        if "source" in slide and slide["source"] not in check.research:
            return [*problems, f"{where}: the source is not among the research facts in facts.json"]
        unknown = unknown_numbers(slide, check.research)
        if unknown:
            problems.append(f"{where}: {', '.join(unknown)} is not in the research facts")
        return problems + self.problems(slide, check)


def variable(id: str, label: str, default: str) -> dict:
    """A HyperFrames composition variable, with the sample value of the fragment."""
    return {"id": id, "type": "string", "label": label, "default": default}


def _engine() -> dict[str, Block]:
    names = sorted(path.parent.name for path in FOLDER.glob("*/__init__.py"))
    return {name: importlib.import_module(f"{__name__}.{name}").BLOCK for name in names}


# The engine blocks, in reelforge/blocks/.
ENGINE = _engine()


@cache
def _pack_blocks(folder: Path) -> dict[str, Block]:
    """The blocks of the `folder` of a brand pack, read once per process: each imported from its
    __init__.py under a name that cannot clash with another brand pack's, and with its folder."""
    found = {}
    prefix = f"_brand_blocks_{zlib.crc32(str(folder).encode()):08x}"
    for init in sorted(folder.glob("*/__init__.py")):
        name = init.parent.name
        spec = importlib.util.spec_from_file_location(f"{prefix}.{name}", init)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        found[name] = replace(module.BLOCK, folder=init.parent)
    return found


def older_layout(block: Block, renderer: Renderer) -> str | None:
    """What a brand pack block written before the Renderer boundary must change, in one line;
    None if nothing: its templates next to __init__.py instead of in the folder of the Renderer,
    its sounds as a function of the scene length instead of Sound items (with `offsets` for those
    that follow the scene), or what the Renderer asks of it (block_problem)."""
    name, target = block.folder.name, block.templates(renderer.name)
    old = sorted(
        path.name
        for format in (*FORMATS, "image")
        for suffix in SUFFIXES
        if (path := block.folder / f"{format}.{suffix}").is_file()
    )
    if old:
        return (
            f"{block.folder}: the templates of the block «{name}» ({', '.join(old)}) are in the"
            f" old place, move them into {target}/"
        )
    if callable(block.sounds):
        return (
            f"{block.folder / '__init__.py'}: BLOCK.sounds of the block «{name}» is a function,"
            " the old style: list its sounds there as Sound(...), and the times that follow the"
            " scene in offsets="
        )
    return renderer.block_problem(block)


@cache
def _checked_pack_blocks(folder: Path, renderer: Renderer) -> dict[str, Block]:
    """The blocks of the `folder` of a brand pack, each in the layout of the Renderer: a block in
    an older layout stops with BrandError, in one line (older_layout)."""
    found = _pack_blocks(folder)
    for block in found.values():
        if problem := older_layout(block, renderer):
            raise brand.BrandError(problem)
    return found


def catalog_of(pack: brand.Brand) -> dict[str, Block]:
    """The catalog with a brand pack: the engine blocks and its own, with the same contract. A
    brand pack block with the name of an engine block, or in an older layout for the project's
    Renderer (renderer.current), stops with BrandError."""
    if pack.blocks is None:
        return ENGINE
    # Imported here: the Renderers read this catalog.
    from reelforge import renderer  # noqa: PLC0415

    found = _checked_pack_blocks(pack.blocks, renderer.current())
    for name, block in found.items():
        if name in ENGINE:
            raise brand.BrandError(
                f"{pack.blocks / name}: «{name}» is already an engine block, pick another name"
            )
        if block.name != name:
            raise brand.BrandError(f"{pack.blocks / name}: its BLOCK is called «{block.name}»")
    return ENGINE | found


# Blocks renamed in English, the engine's and the Auxio brand pack's: an old name in copy.json or
# brand.toml stops with the new one, never guessed.
RENAMED_BLOCKS = {
    "chi": "who",
    "copertina": "cover",
    "domanda": "question",
    "fatto": "fact",
    "foto": "photo",
    "immagine": "image",
    "lista": "list",
    "numero": "number",
    "punto": "point",
    "chiusura": "closing",
    "dove": "where",
    "gancio": "hook",
    "sito": "site",
}


def renamed_block(old: str) -> str:
    """What to say about a block still called by its old name (RENAMED_BLOCKS)."""
    return f"«{old}» is now «{RENAMED_BLOCKS[old]}»: rename it in copy.json or brand.toml"


class Catalog(Mapping[str, Block]):
    """The catalog of the project's blocks: the engine ones and those of its brand pack
    (brand.current), by name."""

    def _blocks(self) -> dict[str, Block]:
        return catalog_of(brand.current())

    def __getitem__(self, name: str) -> Block:
        blocks = self._blocks()
        if name not in blocks and name in RENAMED_BLOCKS:
            sys.exit(f"the block {renamed_block(name)}")
        return blocks[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._blocks())

    def __len__(self) -> int:
        return len(self._blocks())


CATALOG = Catalog()
