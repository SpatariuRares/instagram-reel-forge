"""The Scene Plans of a post, built once from the composed post, its selected formats and its
folders: the carousel, the single image and the reel with its Voiceover and music. `prepare` hands
them to the Renderer, `render` takes the slides and the image from them and Handoff reads the
cover timing from the reel plan, so all see the same scenes.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

from . import compose, presenter_track, voiceover
from .models import model_of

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
) -> PostPlans:
    """The Scene Plans of post `cf` (composed as `post`, its folder in `content`) for `formats`.
    The reel's scenes follow the Voiceover in the post's voices folder; one that does not fit the
    scenes stops here, before anything is written (voiceover.found); its presenter track, if the
    step wrote one, rides on it (presenter_track.attached). `music` finds the source of the music
    for a reel of that many seconds, or None for a silent reel; the reel plan sets its volume
    (compose.reel_plan). Without `music` the reel plan has none."""
    model = model_of(post)
    carousel = compose.carousel_plan(model.carousel(post)) if CAROUSEL in formats else None
    image = compose.image_plan(model.image_slide(post)) if IMAGE in formats else None
    reel, spoken = None, None
    if REEL in formats:
        scenes = model.reel(post)
        spoken = voiceover.found(cf, content, len(scenes))
        spoken = presenter_track.attached(cf, content, spoken)
        reel = compose.reel_plan(post, scenes, spoken)
        source = music(reel.seconds) if music else None
        if source:
            reel = compose.reel_plan(post, scenes, spoken, music=source)
    return PostPlans(carousel, reel, image, spoken)
