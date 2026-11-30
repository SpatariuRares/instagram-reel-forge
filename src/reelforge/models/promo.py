"""The promo model (`"format": "promo"`): the slides of an explainer whose slides are the offer,
the proof and the call to action of copy.json."""

from pathlib import Path

from . import explainer
from .model import Model, explained

FORMAT = "promo"
# The parts of a promotional post in copy.json, in their order: each one a slide.
PARTS = ("offer", "proof", "cta")


def promoted(post: dict) -> list[dict]:
    """The slides of a promotional post: those of an explainer (explained) whose slides are the
    offer, the proof and the call to action of copy.json, in that order; a part still missing
    from an uncomposed copy.json is left out."""
    return explained(post | {"slides": [post[part] for part in PARTS if part in post]})


def _compose(cf: str, folder: Path, copy: dict) -> dict:
    # The rules of the promo model read the models package: imported only when needed.
    from ..content import promo

    return promo(cf, folder, copy)


MODEL = Model(
    name=FORMAT,
    carousel=promoted,
    reel=promoted,
    compose=_compose,
    kinds=explainer.MODEL.kinds,
    music_after_cuts=True,
)
