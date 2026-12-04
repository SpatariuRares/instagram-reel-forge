"""The explainer model (`"format": "explainer"`): a cover, one slide per item of `slides`, the
closing block. Carousel and reel are the same sequence.

Everything about the explainer lives here: its fields in copy.json (FIELDS), how it composes
(compose), the problems of its slides (problems) and the length of its reel (reel_seconds,
within the `reel_seconds` of copy.json). The promo and news-recap models are built like it and
compose with its rules (with_slides)."""

import json
import sys
from pathlib import Path

from reelforge.blocks import CATALOG, RENAMED_BLOCKS, Check, renamed_block

from ..rules import caption_problems
from ..texts import by_source, hook_text
from .model import POINT, Model, explained

FORMAT = "explainer"
# An explainer is not about a company: facts.json has only the research (`research`), and
# copy.json has the rest, with the sources in the caption.
FIELDS = ("name", "hook", "emoji", "slides", "caption", "reel_seconds")


def compose(cf: str, saved: Path, copy: dict) -> dict:
    """An explainer, from its folder `saved`: it already has everything in copy.json; the facts
    are only the research, if any."""
    require(cf, copy, FIELDS)
    return with_slides(saved, copy, copy["slides"], copy["reel_seconds"])


def require(cf: str, copy: dict, fields: tuple[str, ...]) -> None:
    """Stops if copy.json lacks one of `fields`, naming them."""
    missing = [field for field in fields if not copy.get(field)]
    if missing:
        sys.exit(f"copy.json of {cf} without {', '.join(missing)}")


def with_slides(saved: Path, copy: dict, slides: list[dict], max_seconds: int | None) -> dict:
    """copy.json composed with the research of facts.json, if any, once its `slides`, the reel
    length (within `max_seconds`, if given) and the caption follow the rules of the explainer."""
    known = saved / "facts.json"
    found = json.loads(known.read_text()) if known.exists() else {}
    research = found.get("research", [])
    found_problems = problems(slides, research, max_seconds)
    found_problems += caption_problems(copy["caption"], found)
    # The approved illustrations sit next to copy.json, where the render copies them from.
    images = [saved / str(slide["image"]) for slide in slides if "image" in slide]
    found_problems += [f"{image.name} is not in {saved}" for image in images if not image.is_file()]
    if found_problems:
        sys.exit(f"the slides of {copy['name']} do not work:\n" + "\n".join(found_problems))
    return copy | {"research": research, "hook_text": hook_text(copy["hook"]), "images": images}


def problems(slides: list[dict], facts: list[dict], max_seconds: int | None) -> list[str]:
    """The rules of the explainer, and of the promo and news-recap models built like it: each
    slide a block among its own (a point, if it does not pick one), with the block's rules (never
    the same pose twice in a row), then the whole reel within `max_seconds` (the `reel_seconds` of
    copy.json; None, for a news recap, as long as its news)."""
    research = by_source(facts)
    found = []
    for n, slide in enumerate(slides, start=1):
        where = f"slide {n} ({slide.get('title', '')})"
        kind = slide.get("kind", POINT)
        if kind not in MODEL.kinds:
            if kind in RENAMED_BLOCKS:
                found.append(f"{where}: unknown kind «{kind}»: {renamed_block(kind)}")
            else:
                found.append(f"{where}: unknown kind «{kind}», they are {', '.join(MODEL.kinds)}")
            continue
        previous = slides[n - 2] if n > 1 else None
        found += CATALOG[kind].problems_of(slide, Check(where, research, previous=previous))
    if max_seconds is None or found:
        return found
    if (seconds := reel_seconds(slides)) > max_seconds:
        found.append(
            f"the reel lasts {seconds} seconds, more than the {max_seconds} of reel_seconds: "
            "shorten the texts or remove a slide"
        )
    return found


def reel_seconds(slides: list[dict]) -> int:
    """How long the reel of the explainer lasts: the cover (or the image that makes it), one scene
    per slide and the closing."""
    return MODEL.reel_seconds({"slides": slides})


MODEL = Model(
    name=FORMAT,
    carousel=explained,
    reel=explained,
    compose=compose,
    kinds=(POINT, "image"),
    music_after_cuts=True,
)
