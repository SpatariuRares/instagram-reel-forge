"""A post in its two formats: the slides of the carousel and the scenes of the reel, each from its
block of the catalog (reelforge/blocks/), in the page of the format (reelforge/formats/), with the
texts of the post, the timing and the numbering. What belongs to the brand (logo, name, fonts,
the presenter) comes from the brand pack (brand.py); the fixed texts and the `lang` of the page
come in the content language (language.py)."""

import html
import json
import re
import textwrap
from dataclasses import dataclass, replace
from pathlib import Path

from reelforge.blocks import CATALOG, Block, Fill, Sound

from . import brand
from .language import localized
from .models import Model
from .paths import FORMATS
from .presenter import staged
from .rules import WIPE
from .voiceover import ASSET, Voiceover

# Between apostrophes in hand-written pages, between quotes when the HyperFrames app saves them.
VARIABLES = re.compile(r"""data-composition-variables=(?:'([^']*)'|"([^"]*)")""")
SECTION_START = re.compile(r'(<section\b[^>]*?data-start=")\d+(")')
COUNT = re.compile(r'(class="count">)[^<]*(<)')
ROOT_DURATION = re.compile(r'(id="root"[^>]*?data-duration=")([\d.]+)"')
# The start and the duration of the scene, on the root element of the fragment.
TIMES = re.compile(r'data-start="[\d.]+" data-duration="[\d.]+"')
TRACK = re.compile(r'data-track-index="(\d+)"')
# The sounds of the reel format: the music (the engine picks it from the brand pack tracks, as
# long as the reel), lower under a Voiceover, and the whoosh of each cut.
MUSIC = Sound("bgm", "assets/music.mp3", 0, 0.8, 3, fade_in=0.2, fade_out=1.2, hf_id="hf-o2hm")
UNDER_VOICEOVER = 0.3
WHOOSH = Sound("whoosh", "assets/sfx/whoosh-short.mp3", 0.57, 0.8, 3, hf_id="hf-9x5y")
CUT = FORMATS / "reel/cut.html"
# Where the blocks go in the page: their CSS, the slides or the scenes, their scripts.
STYLES, PARTS, SCRIPTS = "      /* blocks */\n", "      <!-- blocks -->\n", "      // blocks\n"
# Where the @font-face rules and the logo of the brand pack go in the page.
FONTS, SYMBOL = "      /* fonts */\n", "      <!-- brand symbol -->\n"
# The brand slot of the blocks; brand pack blocks written before the English engine use the
# second spelling, which still works.
HEADERS = ("<!-- brand -->", "<!-- marchio -->")


# How long a slide of the carousel lasts: one second each.
SLIDE_SECONDS = 1


@dataclass(frozen=True)
class CarouselSlide:
    """A slide of the carousel in its Scene Plan: the slide of the post, its block, its
    background (the one the slide picks or the fixed one of the block; None keeps the block's
    own), its number «n/N» and when it starts and how long it lasts, in seconds."""

    slide: dict
    block: str
    theme: str | None
    number: int
    start: int
    seconds: int = SLIDE_SECONDS


@dataclass(frozen=True)
class CarouselPlan:
    """The Scene Plan of the carousel: its slides in order and its duration."""

    slides: tuple[CarouselSlide, ...]

    @property
    def total(self) -> int:
        return len(self.slides)

    @property
    def seconds(self) -> int:
        return sum(slide.seconds for slide in self.slides)


def carousel_plan(slides: list[dict]) -> CarouselPlan:
    """The slides of the carousel in their order, one per second, each numbered of the total."""
    return CarouselPlan(
        tuple(
            CarouselSlide(
                slide,
                slide["kind"],
                slide.get("theme") or CATALOG[slide["kind"]].theme,
                number,
                start=(number - 1) * SLIDE_SECONDS,
            )
            for number, slide in enumerate(slides, start=1)
        )
    )


@dataclass(frozen=True)
class ReelScene:
    """A scene of the reel in the Scene Plan: its slide, the block it picks, when it starts and
    how long it lasts, in seconds, and the sounds of its block, at their time in the reel."""

    slide: dict
    block: str
    start: float
    seconds: float
    sounds: tuple[Sound, ...]


@dataclass(frozen=True)
class ReelCut:
    """A cut of the reel in the Scene Plan: when its wipe starts, the colour of the wipe (`action`
    or `accent`) and its whoosh."""

    start: float
    colour: str
    whoosh: Sound


@dataclass(frozen=True)
class ReelPlan:
    """The Scene Plan of the reel: its scenes in order, the cuts between them, the music, the
    Voiceover if it has one and how long it lasts."""

    scenes: tuple[ReelScene, ...]
    cuts: tuple[ReelCut, ...]
    music: Sound
    voiceover: Voiceover | None
    seconds: float


def reel_plan(
    post: dict, scenes: list[dict], model: Model, voiceover: Voiceover | None = None
) -> ReelPlan:
    """The Scene Plan of the reel: the scenes one after the other, each as long as its block
    says. With a `voiceover`, one script block per scene: each voiced scene lasts until the next
    script block starts, the last one until the voiceover ends; the scenes after it keep the
    length of their block (voiceover.found sees that the script blocks are not more than the
    scenes). The sounds of each block at their offset from the start of its scene, or where the
    block moves them for the length of the scene. A cut at the start of each scene after the
    first, its wipe centred on the change, its colour in turn and its whoosh with the wipe, on
    the track of the model; the music as long as the reel, on its track, lower under a
    Voiceover."""
    voiced_ends = voiceover.scene_ends() if voiceover else ()
    planned, at = [], 0
    for n, scene in enumerate(scenes):
        block = CATALOG[scene["kind"]]
        voiced = n < len(voiced_ends)
        seconds = round(voiced_ends[n] - at, 2) if voiced else block.seconds(scene, post)
        offsets = block.offsets(seconds)
        sounds = tuple(
            replace(sound, at=round(at + offsets.get(sound.id, sound.at), 2))
            for sound in block.sounds
        )
        planned.append(ReelScene(scene, scene["kind"], at, seconds, sounds))
        at = round(at + seconds, 2)
    cuts = []
    for n, scene in enumerate(planned[1:], start=1):
        start = round(scene.start - WIPE / 2, 2)
        whoosh = replace(WHOOSH, id=f"whoosh-{n}", at=start, track=model.cut_track(n))
        cuts.append(ReelCut(start, "accent" if n % 2 == 0 else "action", whoosh))
    volume = UNDER_VOICEOVER if voiceover else MUSIC.volume
    music = replace(MUSIC, seconds=at, track=model.music_track, volume=volume)
    return ReelPlan(tuple(planned), tuple(cuts), music, voiceover, at)


def carousel(project: Path, post: dict, slides: list[dict]) -> None:
    """The slides of the carousel from its Scene Plan: each in its order, at its second, with its
    number «n/N»; then the duration of the carousel."""
    plan = carousel_plan(slides)
    used = blocks_of(slides)
    fill = Fill("carousel", project, post)
    parts = [
        numbered(
            CATALOG[planned.block].fill(part(planned.slide, "carousel"), planned.slide, fill),
            planned,
            plan.total,
        )
        for planned in plan.slides
    ]
    source = with_variables(assemble("carousel", used, parts), used, post)
    source = ROOT_DURATION.sub(lambda m: f'{m[1]}{plan.seconds:g}"', source, count=1)
    (project / "index.html").write_text(source)


def reel(
    project: Path, post: dict, scenes: list[dict], model: Model, voiceover: Voiceover | None = None
) -> float:
    """The reel of the post from its Scene Plan (reel_plan), written as a HyperFrames
    composition. Returns the duration, for the music."""
    plan = reel_plan(post, scenes, model, voiceover)
    write_reel(project, post, plan)
    return plan.seconds


def write_reel(project: Path, post: dict, plan: ReelPlan) -> None:
    """The HyperFrames composition of a Scene Plan of the reel: each scene in the fragment of its
    block at the start and for the length of the plan, and the wipe of each cut; then every sound
    of the plan as a clip, at the end in the order of their tracks (HyperFrames mixes them in page
    order), the Voiceover on a track above all the others; then the duration."""
    slides = [scene.slide for scene in plan.scenes]
    used = blocks_of(slides)
    fill = Fill("reel", project, post)
    page = (FORMATS / "reel/index.html").read_text()
    parts = []
    for scene in plan.scenes:
        source = CATALOG[scene.block].fill(part(scene.slide, "reel"), scene.slide, fill)
        times = f'data-start="{scene.start:g}" data-duration="{scene.seconds:g}"'
        parts.append(TIMES.sub(times, source, count=1))
    for cut in plan.cuts:
        parts.append(
            CUT.read_text()
            .replace('data-start="0"', f'data-start="{cut.start:g}"')
            .replace("--color-action", f"--color-{cut.colour}")
        )
    sounds = [
        plan.music,
        *(sound for scene in plan.scenes for sound in scene.sounds),
        *(cut.whoosh for cut in plan.cuts),
    ]
    if plan.voiceover:
        tracks = [
            *(int(n) for n in TRACK.findall("".join([page, *parts]))),
            *(s.track for s in sounds),
        ]
        seconds = round(plan.voiceover.seconds, 2)
        sounds.append(Sound("voiceover", ASSET, seconds, 1, 1 + max(tracks)))
    sounds.sort(key=lambda sound: sound.track)
    # The music keeps the indentation it had in the page, so the projects do not change.
    clips = [("      " if sound is plan.music else "") + clip(sound) for sound in sounds]
    source = assemble("reel", used, parts + clips, page)
    source = ROOT_DURATION.sub(
        lambda m: f'{m[1]}{plan.seconds:g}"', with_variables(source, used, post)
    )
    (project / "index.html").write_text(source)


def clip(sound: Sound) -> str:
    """A sound of the Scene Plan as a HyperFrames clip: an <audio> at its time, on its track."""
    hf_id = f'data-hf-id="{sound.hf_id}" ' if sound.hf_id else ""
    fades = "".join(
        f' data-fade-{name}="{seconds:g}"'
        for name, seconds in (("in", sound.fade_in), ("out", sound.fade_out))
        if seconds is not None
    )
    return (
        f'<audio {hf_id}id="{html.escape(sound.id)}" class="clip" data-start="{sound.at:g}"'
        f' data-duration="{sound.seconds:g}" data-track-index="{sound.track}"'
        f' src="{html.escape(sound.src)}" data-volume="{sound.volume:g}"{fades}></audio>\n'
    )


def blocks_of(slides: list[dict]) -> list[Block]:
    """The blocks of the slides, once each, in the order they appear."""
    return [CATALOG[name] for name in dict.fromkeys(slide["kind"] for slide in slides)]


def part(slide: dict, format: str) -> str:
    """The fragment of the block of the slide, with the presenter poses of the brand pack."""
    return staged(CATALOG[slide["kind"]].part(format, "html"), brand.current().presenter)


def assemble(format: str, used: list[Block], parts: list[str], page: str | None = None) -> str:
    """The page of the format with the fragments of the slides in their place and, once per
    block, its CSS inside :where([data-block="…"]) (its rules hold only in its slides, with their
    specificity) and its script; then the fonts and the logo of the brand pack and, in every
    block, the brand slot. The fixed texts of the page (its `lang`) in the content language."""
    page = localized(page or (FORMATS / format / "index.html").read_text())
    styles = "".join(
        textwrap.indent(
            f':where([data-block="{block.name}"]) {{\n'
            + textwrap.indent(block.part(format, "css"), "  ")
            + "}\n",
            "      ",
        )
        for block in used
        if block.part(format, "css")
    )
    scripts = "".join(textwrap.indent(block.part(format, "js"), "      ") for block in used)
    shown = "".join(textwrap.indent(source, "      ") for source in parts)
    pack = brand.current()
    source = (
        page.replace(STYLES, STYLES + styles, 1)
        .replace(PARTS, PARTS + shown, 1)
        .replace(SCRIPTS, SCRIPTS + scripts, 1)
        .replace(FONTS, textwrap.indent(pack.font_faces, "      "), 1)
        .replace(SYMBOL, textwrap.indent(pack.symbol, "      "), 1)
    )
    for header in HEADERS:
        source = source.replace(header, pack.header)
    return source


def with_variables(source: str, used: list[Block], post: dict) -> str:
    """The composition variables of the blocks with the values of the post (those the post does
    not have, the tags, keep the sample value, in the content language), in the attribute of the
    page and in the elements that show them (data-var-text)."""
    variables = {}
    for block in used:
        for variable in block.variables:
            variables.setdefault(
                variable["id"],
                dict(
                    variable,
                    label=localized(variable["label"]),
                    default=localized(variable["default"]),
                ),
            )
    for variable in variables.values():
        variable["default"] = value = post.get(variable["id"], variable["default"])
        shown = re.compile(rf'(data-var-text="{re.escape(variable["id"])}"[^>]*>)[^<]*(<)')
        text = html.escape(value, quote=False)
        source = shown.sub(lambda m, text=text: f"{m[1]}{text}{m[2]}", source)
    attribute = html.escape(json.dumps(list(variables.values()), ensure_ascii=False), quote=True)
    return VARIABLES.sub(lambda _: f"data-composition-variables='{attribute}'", source, count=1)


def numbered(source: str, planned: CarouselSlide, total: int) -> str:
    """The fragment of a slide at its start in the Scene Plan, with its number «n/N»."""
    source = SECTION_START.sub(lambda m: f"{m[1]}{planned.start:g}{m[2]}", source, count=1)
    return COUNT.sub(lambda m: f"{m[1]}{planned.number}/{total}{m[2]}", source, count=1)
