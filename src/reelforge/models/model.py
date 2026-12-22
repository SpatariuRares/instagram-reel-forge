"""The Model contract every model fulfils, engine or brand pack, and the helpers the engine models
share: the slides of an explainer (explained) are also those of the promo model; the rules of the
models built like it (require, with_slides, slide_problems) and the check of the slides every model
stops on (stop_on, not_beside) are written once here."""

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from reelforge.blocks import CATALOG, RENAMED_BLOCKS, Check, renamed_block

from .. import brand, loudness, post_formats
from ..rules import COVER_MARGIN, WIPE, caption_problems, reference_problems
from ..texts import by_source, hook_text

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
    # The level of its reel, in integrated LUFS (loudness.py): the social level by default.
    loudness: float = loudness.TARGET
    # The reel Scene Plan the model builds itself (a montage of the author's footage), from the
    # post id, the composed post, the content folder and the renders folder, in place of one
    # scene per block (compose.reel_plan); and the moment of its cover from copy.json, in
    # seconds, in place of the end of the first scene.
    reel_plan: Callable[[str, dict, Path, Path], object] | None = None
    cover: Callable[[dict], float] | None = None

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
        if self.cover is not None:
            # The first scene that puts the cover at that moment (rules.cover_ms).
            return round(self.cover(copy) + WIPE / 2 + COVER_MARGIN, 3)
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


REEL_SECONDS = "reel_seconds"


def makes_reel(copy: dict) -> bool:
    """Whether the post of copy.json `copy` makes a reel: `reel` among its formats
    (post_formats). A post without one (a carousel or an image only) has no length. A wrong
    `formats` counts as a reel here: the commands stop on it with its reason."""
    try:
        return "reel" in post_formats.of(copy)
    except post_formats.FormatsError:
        return True


def require(cf: str, copy: dict, fields: tuple[str, ...]) -> None:
    """Stops if copy.json lacks one of `fields`, naming them. A post that makes no reel
    (makes_reel) does not need `reel_seconds`."""
    if not makes_reel(copy):
        fields = tuple(field for field in fields if field != REEL_SECONDS)
    missing = [field for field in fields if not copy.get(field)]
    if missing:
        sys.exit(f"copy.json of {cf} without {', '.join(missing)}")


def stop_on(copy: dict, found: list[str]) -> None:
    """Stops with the problems `found` in the slides of the post of `copy`, if any."""
    if found:
        sys.exit(f"the slides of {copy['name']} do not work:\n" + "\n".join(found))


def not_beside(saved: Path, images: list[Path]) -> list[str]:
    """The approved illustrations or pictures of the post that are not next to its copy.json, in
    the folder `saved`, where the render copies them from."""
    return [f"{image.name} is not in {saved}" for image in images if not image.is_file()]


def with_slides(
    model: Model, saved: Path, copy: dict, slides: list[dict], max_seconds: int | None
) -> dict:
    """copy.json composed with the research of facts.json, if any, once its `slides`, the length
    of the reel of `model` (within `max_seconds`, if given and the post makes a reel) and the
    caption follow the rules of the models built like the explainer (slide_problems)."""
    known = saved / "facts.json"
    found = json.loads(known.read_text()) if known.exists() else {}
    research = found.get("research", [])
    if not makes_reel(copy):
        max_seconds = None
    problems = slide_problems(model, slides, research, max_seconds, copy)
    problems += variety_problems(slides, copy)
    problems += caption_problems(copy["caption"], found)
    problems += reference_problems(found, slides)
    images = [saved / str(slide["image"]) for slide in slides if "image" in slide]
    stop_on(copy, problems + not_beside(saved, images))
    return copy | {"research": research, "hook_text": hook_text(copy["hook"]), "images": images}


def variety_problems(slides: list[dict], copy: dict) -> list[str]:
    """The variety the brand pack asks of a carousel ([variety] compositions): at least that many
    different compositions, a block with its layout, among the slides of copy.json. Only for a
    post that makes a carousel."""
    least = brand.current().min_compositions
    try:
        makes_carousel = "carousel" in post_formats.of(copy)
    except post_formats.FormatsError:
        makes_carousel = True
    if least is None or not makes_carousel or not slides:
        return []
    used = sorted(
        {
            str(slide.get("kind", POINT)) + (f"/{slide['layout']}" if slide.get("layout") else "")
            for slide in slides
        }
    )
    if len(used) >= least:
        return []
    return [
        f"the carousel uses {len(used)} compositions ({', '.join(used)}), the brand pack asks "
        f"for at least {least} ([variety] compositions of brand.toml): change the block (kind) "
        "or the layout of some slides"
    ]


def slide_problems(
    model: Model,
    slides: list[dict],
    facts: list[dict],
    max_seconds: int | None,
    post: dict | None = None,
) -> list[str]:
    """The rules of the models built like the explainer: each slide a block among the kinds of
    `model` (a point, if it does not pick one), with the block's rules (never the same pose twice
    in a row), then the reel `model` declares for the post (`post` with these `slides`) within
    `max_seconds` (the `reel_seconds` of copy.json; None, for a news recap, as long as its
    news)."""
    research = by_source(facts)
    found = []
    for n, slide in enumerate(slides, start=1):
        where = f"slide {n} ({slide.get('title', '')})"
        kind = slide.get("kind", POINT)
        if kind not in model.kinds:
            if kind in RENAMED_BLOCKS:
                found.append(f"{where}: unknown kind «{kind}»: {renamed_block(kind)}")
            else:
                found.append(f"{where}: unknown kind «{kind}», they are {', '.join(model.kinds)}")
            continue
        previous = slides[n - 2] if n > 1 else None
        found += CATALOG[kind].problems_of(slide, Check(where, research, previous=previous))
    if max_seconds is None or found:
        return found
    if (seconds := model.reel_seconds((post or {}) | {"slides": slides})) > max_seconds:
        found.append(
            f"the reel lasts {seconds} seconds, more than the {max_seconds} of reel_seconds: "
            "shorten the texts or remove a slide"
        )
    return found
