"""The Scene Plans of a post, as data: an image frame, carousel slides or reel scenes, each
from its block of the catalog (reelforge/blocks/), with their order, timing, numbering, cuts and
sounds and the Voiceover. The Engine hands them to the Renderer of the project (renderer.py),
which makes them pages, video and images."""

from copy import deepcopy
from dataclasses import dataclass, field, replace

from reelforge.blocks import CATALOG, Sound

from . import brand, presenter_track
from .models import model_of
from .presenter_track import TalkingScene
from .rules import WIPE
from .voiceover import Voiceover

# The sounds of the reel format: the music (the engine picks it from the brand pack tracks, as
# long as the reel), lower under a Voiceover, the whoosh of each cut and the Voiceover, from the
# start of the reel at full volume. These are timing/mixing cues, not default audio sources: the
# Scene Plan gives each its absolute source file, and the Renderer stages it in its own layout.
MUSIC = Sound("bgm", "", 0, 0.8, fade_in=0.2, fade_out=1.2)
UNDER_VOICEOVER = 0.3
WHOOSH = Sound("whoosh", "", 0.57, 0.8, role="cut")
VOICEOVER = Sound("voiceover", "", 0, 1)


# How long a static frame lasts, standalone or in a carousel.
SLIDE_SECONDS = 1


@dataclass(frozen=True, init=False)
class ImagePlan:
    """The Scene Plan of a single image: the slide, its block and the frame duration."""

    _slide: dict = field(repr=False)
    block: str
    seconds: int

    def __init__(self, slide: dict, block: str, seconds: int = SLIDE_SECONDS) -> None:
        object.__setattr__(self, "_slide", deepcopy(slide))
        object.__setattr__(self, "block", block)
        object.__setattr__(self, "seconds", seconds)

    @property
    def slide(self) -> dict:
        """Give the Renderer a working dictionary without sharing the planned slide."""
        return deepcopy(self._slide)


def image_plan(slide: dict) -> ImagePlan:
    return ImagePlan(slide, slide["kind"])


@dataclass(frozen=True)
class CarouselSlide:
    """A slide of the carousel in its Scene Plan: the slide of the post, its block, its number
    «n/N» and when it starts and how long it lasts, in seconds."""

    slide: dict
    block: str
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
            CarouselSlide(slide, slide["kind"], number, start=(number - 1) * SLIDE_SECONDS)
            for number, slide in enumerate(slides, start=1)
        )
    )


@dataclass(frozen=True)
class ReelScene:
    """A scene of the reel in the Scene Plan: its slide, the block it picks, when it starts and
    how long it lasts, in seconds, the sounds of its block, at their time in the reel, and the
    lip sync of its presenter if she is in a talking pose and the Voiceover has a presenter
    track."""

    slide: dict
    block: str
    start: float
    seconds: float
    sounds: tuple[Sound, ...]
    presenter: TalkingScene | None = None


@dataclass(frozen=True)
class ReelCut:
    """A cut of the reel in the Scene Plan: when its wipe starts, the colour of the wipe (`action`
    or `accent`) and its whoosh."""

    start: float
    colour: str
    whoosh: Sound | None


@dataclass(frozen=True)
class ReelPlan:
    """The Scene Plan of the reel: its scenes in order, the cuts between them, the music, the
    sound of the Voiceover if it has one, how long it lasts and whether the music mixes after the
    whooshes of the cuts (the model says it) instead of before them."""

    scenes: tuple[ReelScene, ...]
    cuts: tuple[ReelCut, ...]
    music: Sound | None
    voiceover: Sound | None
    seconds: float
    music_after_cuts: bool = False


def reel_plan(
    post: dict, scenes: list[dict], voiceover: Voiceover | None = None, *, music: str | None = None
) -> ReelPlan:
    """The Scene Plan of the reel: the scenes one after the other, each as long as its block
    says. With a `voiceover`, one script block per scene: each voiced scene lasts until the next
    script block starts, the last one until the voiceover ends; the scenes after it keep the
    length of their block (voiceover.found sees that the script blocks are not more than the
    scenes). The sounds of each block at their offset from the start of its scene, or where the
    block moves them for the length of the scene. A cut at the start of each scene after the
    first, its wipe centred on the change, its colour in turn and its whoosh with the wipe; the
    music as long as the reel, lower under a Voiceover, mixed where the model of the post says;
    the Voiceover as long as voice.wav, in hundredths of a second. `music` is the absolute source
    of the track; the Voiceover's source is its voice.wav, made absolute."""
    voiced_ends = voiceover.scene_ends() if voiceover else ()
    planned, at = [], 0
    for n, scene in enumerate(scenes):
        block = CATALOG[scene["kind"]]
        voiced = n < len(voiced_ends)
        seconds = round(voiced_ends[n] - at, 2) if voiced else block.seconds(scene, post)
        offsets = block.offsets(seconds)
        sounds = tuple(
            replace(sound, at=round(at + offsets.get(sound.id, sound.at), 2))
            for cue in block.sounds
            if (sound := effect(cue)) is not None
        )
        track = voiceover.track if voiced and voiceover else None
        lips = presenter_track.talking_scene(post, scene, at, seconds, track) if track else None
        planned.append(ReelScene(scene, scene["kind"], at, seconds, sounds, lips))
        at = round(at + seconds, 2)
    cuts = []
    for n, scene in enumerate(planned[1:], start=1):
        start = round(scene.start - WIPE / 2, 2)
        cue = effect(WHOOSH)
        whoosh = replace(cue, id=f"whoosh-{n}", at=start) if cue else None
        cuts.append(ReelCut(start, "accent" if n % 2 == 0 else "action", whoosh))
    volume = UNDER_VOICEOVER if voiceover else MUSIC.volume
    music = replace(MUSIC, src=music, seconds=at, volume=volume) if music else None
    spoken = (
        replace(VOICEOVER, src=str(voiceover.wav.absolute()), seconds=round(voiceover.seconds, 2))
        if voiceover
        else None
    )
    after_cuts = model_of(post).music_after_cuts
    return ReelPlan(tuple(planned), tuple(cuts), music, spoken, at, after_cuts)


def effect(cue: Sound) -> Sound | None:
    """Resolve only declared roles, to the absolute file in the brand pack's effects folder
    (style.sfx); explicit custom-block sources keep their meaning."""
    if cue.role is None:
        return cue
    pack = brand.current()
    source = pack.sfx_roles.get(cue.role)
    if not source or pack.sfx is None:
        return None
    return replace(cue, src=str((pack.sfx / source).absolute()), role=None)
