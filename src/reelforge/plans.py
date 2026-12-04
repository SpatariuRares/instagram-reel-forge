"""The Scene Plans of a post, built once from the composed post, its selected formats and its
folders: the carousel, the single image and the reel with its Voiceover. `prepare` hands them to
the Renderer and Handoff reads the cover timing from the reel plan, so both see the same scenes.
"""

from collections.abc import Collection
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


def of(cf: str, post: dict, content: Path, formats: Collection[str]) -> PostPlans:
    """The Scene Plans of post `cf` (composed as `post`, its folder in `content`) for `formats`.
    The reel's scenes follow the Voiceover in the post's voices folder; one that does not fit the
    scenes stops here, before anything is written (voiceover.found); its presenter track, if the
    step wrote one, rides on it (presenter_track.attached). The reel plan has no music:
    its source is found in the Renderer project."""
    model = model_of(post)
    carousel = compose.carousel_plan(model.carousel(post)) if CAROUSEL in formats else None
    image = compose.image_plan(model.image_slide(post)) if IMAGE in formats else None
    reel, spoken = None, None
    if REEL in formats:
        scenes = model.reel(post)
        spoken = voiceover.found(cf, content, len(scenes))
        spoken = presenter_track.attached(cf, content, spoken)
        reel = compose.reel_plan(post, scenes, spoken)
    return PostPlans(carousel, reel, image, spoken)
