"""The Model contract every model fulfils, engine or brand pack, and the helpers the engine models
share: the slides of an explainer (explained) are also those of the promo model."""

import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from reelforge.blocks import CATALOG

from .. import brand
from ..texts import hook_text

# The block of a slide of an explainer that does not pick one (`kind`).
POINT = "point"
# The backgrounds of the slides of an explainer, in turn, and the side of the presenter,
# alternating; the cover always on lime.
POINT_THEMES = ("chiaro", "nero", "tenue")
SIDES = ("destra", "sinistra")
COVER_THEME = "lime"


@dataclass(frozen=True)
class Model:
    name: str
    # The slides of the carousel and the scenes of the reel, from the composed post: each with
    # its block (`kind`) and its texts.
    carousel: Callable[[dict], list[dict]]
    reel: Callable[[dict], list[dict]]
    # The post composed from copy.json (`copy`) and the facts of the post folder: the name, the
    # folder and copy.json. Stops with the rules that do not hold.
    compose: Callable[[str, Path, dict], dict]
    # The blocks the slides of copy.json can pick, in the order of the messages.
    kinds: tuple[str, ...] = ()
    # In the reel, the music mixes after the whooshes of the cuts instead of before them: the
    # sounds are mixed in order, and another order changes the audio.
    music_after_cuts: bool = False
    # The slide of a standalone image. Without one, the first carousel slide is the image.
    image: Callable[[dict], dict] | None = None

    def image_slide(self, post: dict) -> dict:
        slide = (
            self.image(post) if self.image is not None else next(iter(self.carousel(post)), None)
        )
        if not slide:
            sys.exit(f"{self.name}: the model does not produce a slide for image")
        return slide

    def reel_seconds(self, post: dict) -> float:
        """How long the reel lasts: the sum of its scenes."""
        return sum(CATALOG[scene["kind"]].seconds(scene, post) for scene in self.reel(post))

    def first_scene(self, copy: dict) -> float:
        """How long the first scene of the reel lasts, from copy.json even uncomposed: it asks its
        block, with the hook without emoji (empty, if copy.json has none)."""
        post = copy | {"hook_text": hook_text(copy.get("hook", ""))}
        scene = self.reel(post)[0]
        return CATALOG[scene["kind"]].seconds(scene, post)


def closing() -> list[dict]:
    """The closing block of the brand pack, as the last slide or scene: none without one."""
    block = brand.current().closing
    return [{"kind": block}] if block else []


def explained(post: dict) -> list[dict]:
    """The slides of an explainer: the cover, one per item of `slides` in copy.json (a point, if
    it does not pick another block), with the backgrounds in turn and the presenter right and left
    if the slide does not pick the side, and the closing block of the brand pack, if it has one. A
    first slide of a block that can open the post (an image) is the cover, on lime, in place of
    `cover`."""
    slides = [{"kind": POINT, **slide} for slide in post.get("slides", [])]
    cover = {"kind": "cover"}
    if slides and getattr(CATALOG.get(slides[0]["kind"]), "opens", False):
        cover = dict(slides.pop(0), cover=True, theme=COVER_THEME)
    middle = [
        {"side": SIDES[n % 2], **slide, "theme": POINT_THEMES[n % 3]}
        for n, slide in enumerate(slides)
    ]
    return [cover, *middle, *closing()]
