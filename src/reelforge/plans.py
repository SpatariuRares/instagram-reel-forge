"""The Scene Plans of a post, built once from the composed post, its selected formats and its
folders: the carousel, the single image and the reel with its Voiceover and music, each with the
sources the Renderer stages (the presenter poses it shows, the approved illustrations, the cover
art). `prepare` hands them to the Renderer, `render` takes the slides, the image and the audio
facts of the reel from them and hands the reel Scene Plan to Handoff, which reads the cover timing
from it, so all see the same scenes.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass, replace
from pathlib import Path

from reelforge.blocks import CATALOG

from . import brand, compose, paths, presenter_track, voiceover
from .assets import hook_size
from .models import model_of
from .presenter import outfit_of, pose, wardrobe

# The formats of a post, one Scene Plan each.
CAROUSEL, REEL, IMAGE = "carousel", "reel", "image"


@dataclass(frozen=True)
class PostPlans:
    """The Scene Plans of the selected formats (None for a format not selected) and the
    Voiceover of the reel, if the post has one."""

    carousel: compose.CarouselPlan | None = None
    reel: compose.ReelPlan | None = None
    image: compose.ImagePlan | None = None
    voiceover: voiceover.Voiceover | None = None


def of(
    cf: str,
    post: dict,
    content: Path,
    formats: Collection[str],
    *,
    music: Callable[[float], str | None] | None = None,
    out: Path | None = None,
) -> PostPlans:
    """The Scene Plans of post `cf` (composed as `post`, its folder in `content`) for `formats`.
    The reel's scenes follow the Voiceover in the post's voices folder; one that does not fit the
    scenes stops here, before anything is written (voiceover.found); its presenter track, if the
    step wrote one, rides on it (presenter_track.attached). `music` finds the source of the music
    for a reel of that many seconds, or None for a silent reel; the reel Scene Plan is built once
    and then given that music at its volume (compose.scored). Without `music` it has none. A
    model that builds its own reel Scene Plan (a montage, Model.reel_plan) builds it here from
    the renders folder `out` (the project's, without), with no music."""
    model = model_of(post)
    carousel, image, reel, spoken = None, None, None, None
    if CAROUSEL in formats:
        carousel = compose.carousel_plan(model.carousel(post))
        slides = [slide.slide for slide in carousel.slides]
        carousel = replace(carousel, sources=sources(cf, post, content, slides))
    if IMAGE in formats:
        planned = compose.image_plan(model.image_slide(post))
        slide = planned.slide
        image = compose.ImagePlan(
            slide, planned.block, planned.seconds, sources(cf, post, content, [slide])
        )
    if REEL in formats and model.reel_plan is not None:
        reel = model.reel_plan(cf, post, content, paths.OUT if out is None else out)
        spoken = voiceover.found(cf, content, 1)
        reel = replace(reel, sources=sources(cf, post, content, []))
    elif REEL in formats:
        scenes = model.reel(post)
        spoken = voiceover.found(cf, content, len(scenes))
        spoken = presenter_track.attached(cf, content, spoken)
        reel = compose.reel_plan(post, scenes, spoken)
        source = music(reel.seconds) if music else None
        if source:
            reel = compose.scored(reel, source)
        reel = replace(reel, sources=sources(cf, post, content, scenes, switched(post, spoken)))
    return PostPlans(carousel, reel, image, spoken)


def sources(
    cf: str, post: dict, content: Path, slides: list[dict], talking: tuple[str, ...] = ()
) -> compose.Sources:
    """What the Renderer stages for a format of the post showing `slides`: the poses of the roles
    of their blocks, those the slides pick and the `talking` poses, in the outfit of the post
    (stops if one is missing); the approved illustrations next to copy.json, if the post has
    them (content.composed); and the cover art of the brand pack. Without a presenter in the
    brand pack the blocks remove her (hyperframes.staged)."""
    pack = brand.current()
    dressed = None
    if pack.presenter:
        presenter = pack.presenter
        poses = tuple(
            dict.fromkeys(
                name
                for slide in slides
                for name in (
                    *(pose(presenter, role) for role in CATALOG[slide["kind"]].poses),
                    *filter(None, [slide.get("pose")]),
                )
            )
        )
        poses += talking
        if poses:
            dressed = wardrobe(presenter, outfit_of(post, presenter), poses)
    images = post.get("images")
    illustrations = None if images is None else tuple(Path(i).absolute() for i in images)
    size = None if pack.art else hook_size(post.get("hook_text", ""))
    cover = compose.Cover(pack.art, cf, content, size)
    return compose.Sources(dressed, illustrations, cover)


def switched(post: dict, spoken: voiceover.Voiceover | None) -> tuple[str, ...]:
    """The talking poses of the post's outfit the pose track of the Voiceover switches to, which
    the reel must dress too (pose_track.py)."""
    presenter = brand.current().presenter
    if presenter is None or spoken is None or spoken.track is None:
        return ()
    talking = presenter.talking.get(outfit_of(post, presenter), ())
    return tuple(dict.fromkeys(pose for _, pose in spoken.track.poses if pose in talking))
