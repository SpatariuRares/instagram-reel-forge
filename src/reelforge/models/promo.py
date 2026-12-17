"""The promo model (`"format": "promo"`): the slides of an explainer whose slides are the offer,
the proof and the call to action of copy.json.

Its rules live here: its fields in copy.json (FIELDS) and how it composes (compose), with the
rules of the explainer's slides and the length of its own reel (model.with_slides)."""

import sys
from pathlib import Path

from . import explainer
from .model import Model, explained, require, with_slides

FORMAT = "promo"
# The parts of a promotional post in copy.json, in their order: each one a slide.
PARTS = ("offer", "proof", "cta")
# A promotional post is built like an explainer, with the offer, the proof and the call to action
# in place of `slides`.
FIELDS = ("name", "hook", "emoji", *PARTS, "caption", "reel_seconds")


def promoted(post: dict) -> list[dict]:
    """The slides of a promotional post: those of an explainer (explained) whose slides are the
    offer, the proof and the call to action of copy.json, in that order; a part still missing
    from an uncomposed copy.json is left out."""
    return explained(post | {"slides": [post[part] for part in PARTS if part in post]})


def compose(cf: str, saved: Path, copy: dict) -> dict:
    """A promotional post, from its folder `saved`: like an explainer, its offer, proof and call
    to action are slides with the rules of the explainer's, so the figures and the source of the
    proof must be among the research facts."""
    require(cf, copy, FIELDS)
    if wrong := [part for part in PARTS if not isinstance(copy[part], dict)]:
        sys.exit(f"copy.json of {cf}: {', '.join(wrong)} is not a slide (an object)")
    slides = [copy[part] for part in PARTS]
    return with_slides(MODEL, saved, copy, slides, copy.get("reel_seconds"))


MODEL = Model(
    name=FORMAT,
    carousel=promoted,
    reel=promoted,
    compose=compose,
    kinds=explainer.MODEL.kinds,
    music_after_cuts=True,
)
