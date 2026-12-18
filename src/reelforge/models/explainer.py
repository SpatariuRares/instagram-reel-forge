"""The explainer model (`"format": "explainer"`): a cover, one slide per item of `slides`, the
closing block. Carousel and reel are the same sequence.

Everything about the explainer lives here: its fields in copy.json (FIELDS), how it composes
(compose), the problems of its slides (problems) and the length of its reel (reel_seconds,
within the `reel_seconds` of copy.json). The promo and news-recap models are built like it and
compose with the same rules, each with its own reel (model.with_slides)."""

from pathlib import Path

from .model import POINT, Model, explained, require, slide_problems, with_slides

FORMAT = "explainer"
# An explainer is not about a company: facts.json has only the research (`research`), and
# copy.json has the rest, with the sources in the caption.
FIELDS = ("name", "hook", "emoji", "slides", "caption", "reel_seconds")


def compose(cf: str, saved: Path, copy: dict) -> dict:
    """An explainer, from its folder `saved`: it already has everything in copy.json; the facts
    are only the research, if any. Without a reel among its formats, no reel_seconds."""
    require(cf, copy, FIELDS)
    return with_slides(MODEL, saved, copy, copy["slides"], copy.get("reel_seconds"))


def problems(slides: list[dict], facts: list[dict], max_seconds: int | None) -> list[str]:
    """The rules of the explainer (model.slide_problems): each slide a block among its own (a
    point, if it does not pick one), with the block's rules, then the whole reel within
    `max_seconds` (the `reel_seconds` of copy.json)."""
    return slide_problems(MODEL, slides, facts, max_seconds)


def reel_seconds(slides: list[dict]) -> int:
    """How long the reel of the explainer lasts: the cover (or the image that makes it), one scene
    per slide and the closing."""
    return MODEL.reel_seconds({"slides": slides})


MODEL = Model(
    name=FORMAT,
    carousel=explained,
    reel=explained,
    compose=compose,
    kinds=(POINT, "image", "scene3d"),
    music_after_cuts=True,
)
