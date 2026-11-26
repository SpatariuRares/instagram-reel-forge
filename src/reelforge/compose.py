"""A post in its two formats: the slides of the carousel and the scenes of the reel, each from its
block of the catalog (reelforge/blocks/), in the page of the format (reelforge/formats/), with the
texts of the post, the timing and the numbering. What belongs to the brand (logo, name, fonts,
the presenter) comes from the brand pack (brand.py); the fixed texts and the `lang` of the page
come in the content language (language.py)."""

import html
import json
import re
import textwrap
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from reelforge.blocks import CATALOG, Block, Fill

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
# The sounds of a block: in the fragment the time is from the start of the scene («+1.35»).
AUDIO = re.compile(r"[ \t]*<audio\b[^>]*></audio>\n?")
OFFSET = re.compile(r'((?<![\w-])id="([^"]+)"[^>]*?data-start=")\+([\d.]+)"')
TRACK = re.compile(r'data-track-index="(\d+)"')
VOLUME = re.compile(r'data-volume="[\d.]+"')
# The voiceover, at full volume from the start of the reel, and the music under it.
VOICEOVER = (
    '<audio id="voiceover" class="clip" data-start="0" data-duration="{seconds:g}"'
    ' data-track-index="{track}" src="{src}" data-volume="1"></audio>\n'
)
UNDER_VOICEOVER = 0.3
CUT = FORMATS / "reel/cut.html"
# Where the blocks go in the page: their CSS, the slides or the scenes, their scripts.
STYLES, PARTS, SCRIPTS = "      /* blocks */\n", "      <!-- blocks -->\n", "      // blocks\n"
# Where the @font-face rules and the logo of the brand pack go in the page.
FONTS, SYMBOL = "      /* fonts */\n", "      <!-- brand symbol -->\n"
# The brand slot of the blocks; brand pack blocks written before the English engine use the
# second spelling, which still works.
HEADERS = ("<!-- brand -->", "<!-- marchio -->")


@dataclass(frozen=True)
class ReelScene:
    """A scene of the reel in the Scene Plan: its slide, the block it picks, when it starts and
    how long it lasts, in seconds, and when its block's effects play, from its start, if not at
    the time written in the fragment."""

    slide: dict
    block: str
    start: float
    seconds: float
    sounds: Mapping[str, float]

    def sound_at(self, sound: str, written: float) -> float:
        """When a sound of the scene plays in the reel: at its offset in the plan or, if the block
        does not time it, at the `written` one of the fragment, from the start of the scene."""
        return round(self.start + self.sounds.get(sound, written), 2)


@dataclass(frozen=True)
class ReelCut:
    """A cut of the reel in the Scene Plan: when its wipe starts, the colour of the wipe (`action`
    or `accent`) and the track of its whoosh."""

    start: float
    colour: str
    track: int


@dataclass(frozen=True)
class ReelMusic:
    """The music of the reel in the Scene Plan: how long it plays, its track and whether it plays
    lower, under a Voiceover."""

    seconds: float
    track: int
    under_voiceover: bool


@dataclass(frozen=True)
class ReelPlan:
    """The Scene Plan of the reel: its scenes in order, the cuts between them, the music, the
    Voiceover if it has one and how long it lasts."""

    scenes: tuple[ReelScene, ...]
    cuts: tuple[ReelCut, ...]
    music: ReelMusic
    voiceover: Voiceover | None
    seconds: float


def reel_plan(
    post: dict, scenes: list[dict], model: Model, voiceover: Voiceover | None = None
) -> ReelPlan:
    """The Scene Plan of the reel: the scenes one after the other, each as long as its block
    says. With a `voiceover`, one script block per scene: each voiced scene lasts until the next
    script block starts, the last one until the voiceover ends; the scenes after it keep the
    length of their block (voiceover.found sees that the script blocks are not more than the
    scenes). A cut at the start of each scene after the first, its wipe centred on the change and
    its colour in turn; the music as long as the reel."""
    voiced_ends = voiceover.scene_ends() if voiceover else ()
    planned, at = [], 0
    for n, scene in enumerate(scenes):
        block = CATALOG[scene["kind"]]
        voiced = n < len(voiced_ends)
        seconds = round(voiced_ends[n] - at, 2) if voiced else block.seconds(scene, post)
        planned.append(ReelScene(scene, scene["kind"], at, seconds, block.sounds(seconds)))
        at = round(at + seconds, 2)
    cuts = tuple(
        ReelCut(
            round(scene.start - WIPE / 2, 2),
            "accent" if n % 2 == 0 else "action",
            model.cut_track(n),
        )
        for n, scene in enumerate(planned[1:], start=1)
    )
    music = ReelMusic(at, model.music_track, voiceover is not None)
    return ReelPlan(tuple(planned), cuts, music, voiceover, at)


def carousel(project: Path, post: dict, slides: list[dict]) -> None:
    """The slides of the carousel in their order, one per second, each with its number «n/N»."""
    used = blocks_of(slides)
    fill = Fill("carousel", project, post)
    parts = [CATALOG[slide["kind"]].fill(part(slide, "carousel"), slide, fill) for slide in slides]
    source = assemble("carousel", used, parts)
    (project / "index.html").write_text(number_slides(with_variables(source, used, post)))


def reel(
    project: Path, post: dict, scenes: list[dict], model: Model, voiceover: Voiceover | None = None
) -> float:
    """The scenes of the reel one after the other, each as long as its block says, with its
    sounds at the right time and a cut (wipe and whoosh) at the start of each one after the first;
    then the music and the duration. The sounds go at the end, in the order of their tracks.
    With a `voiceover`, one script block per scene: each voiced scene lasts until the next
    script block starts, the last one until the voiceover ends; the scenes after it keep the
    length of their block (voiceover.found sees that the script blocks are not more than the
    scenes). Returns the duration, for the music."""
    used = blocks_of(scenes)
    fill = Fill("reel", project, post)
    page = (FORMATS / "reel/index.html").read_text()
    sounds = AUDIO.findall(page)
    page = AUDIO.sub("", page)
    voiced_ends = voiceover.scene_ends() if voiceover else ()
    parts, starts, at = [], [], 0
    for n, scene in enumerate(scenes):
        # The block of the catalog the scene picks; a voiced scene lasts as its script block.
        block = CATALOG[scene["kind"]]
        voiced = n < len(voiced_ends)
        seconds = round(voiced_ends[n] - at, 2) if voiced else block.seconds(scene, post)
        source = block.fill(part(scene, "reel"), scene, fill)
        source = TIMES.sub(f'data-start="{at:g}" data-duration="{seconds:g}"', source, count=1)
        offsets = block.sounds(seconds)

        def timed(match: re.Match, at: float = at, offsets: dict = offsets) -> str:
            offset = offsets.get(match[2], float(match[3]))
            return f'{match[1]}{round(at + offset, 2):g}"'

        source = OFFSET.sub(timed, source)
        sounds += AUDIO.findall(source)
        parts.append(AUDIO.sub("", source))
        starts.append(at)
        at = round(at + seconds, 2)
    for n, change in enumerate(starts[1:], start=1):
        cut = (
            CUT.read_text()
            .replace('data-start="0"', f'data-start="{round(change - WIPE / 2, 2):g}"')
            .replace('id="whoosh-1"', f'id="whoosh-{n}"')
            .replace("--color-action", "--color-accent" if n % 2 == 0 else "--color-action")
        )
        parts.append(AUDIO.sub("", cut))
        track = f'data-track-index="{model.cut_track(n)}"'
        sounds += [TRACK.sub(track, whoosh) for whoosh in AUDIO.findall(cut)]
    # The music, the first sound of the page, as long as the reel.
    sounds[0] = TRACK.sub(
        f'data-track-index="{model.music_track}"',
        sounds[0].replace('data-duration="0"', f'data-duration="{at:g}"'),
    )
    if voiceover:
        # The voiceover on a track of its own, above all the others of the page.
        sounds[0] = VOLUME.sub(f'data-volume="{UNDER_VOICEOVER}"', sounds[0])
        track = 1 + max(int(n) for n in TRACK.findall("".join([page, *parts, *sounds])))
        sounds.append(VOICEOVER.format(seconds=round(voiceover.seconds, 2), track=track, src=ASSET))
    sounds.sort(key=lambda sound: int(TRACK.search(sound)[1]))
    source = assemble("reel", used, parts + sounds, page)
    source = ROOT_DURATION.sub(lambda m: f'{m[1]}{at:g}"', with_variables(source, used, post))
    (project / "index.html").write_text(source)
    return at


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


def number_slides(source: str) -> str:
    """Every slide at its second, with its number «n/N», and the total duration."""
    total = len(SECTION_START.findall(source))
    starts, numbers = iter(range(total)), iter(range(1, total + 1))
    source = SECTION_START.sub(lambda m: f"{m[1]}{next(starts)}{m[2]}", source)
    source = COUNT.sub(lambda m: f"{m[1]}{next(numbers)}/{total}{m[2]}", source)
    return ROOT_DURATION.sub(lambda m: f'{m[1]}{total}"', source, count=1)
