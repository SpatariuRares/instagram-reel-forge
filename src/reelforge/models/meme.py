"""The meme model (`"format": "meme"`): one image, the picture of copy.json with the setup above
it. The image post is the meme alone; the reel adds the closing block.

Its rules live here: its fields in copy.json (FIELDS), how it composes (compose) and the problems
of its image (problems). A meme has no facts: everything is in copy.json, the picture next to it."""

import sys
from pathlib import Path

from reelforge.blocks import CATALOG, Check

from ..rules import caption_problems
from ..texts import hook_text
from .explainer import require
from .model import Model, closing

FORMAT = "meme"
# The setup, the punchline (the hook) and the picture that carries them, in copy.json.
FIELDS = ("name", "setup", "hook", "image", "caption")
# The setup of a meme is the title of its image block: the messages call it as copy.json does.
SETUP = {"title": "setup"}


def meme_image(post: dict) -> dict:
    """The slide of a meme: one image (`image`), the picture of copy.json with the setup on the
    line above it; the punchline is the hook, in the lettering of the picture."""
    return {"kind": "image", "image": post.get("image", ""), "title": post.get("setup", "")}


def meme_slides(post: dict) -> list[dict]:
    return [meme_image(post)]


def compose(cf: str, saved: Path, copy: dict) -> dict:
    """A meme, from its folder `saved`: everything is in copy.json, the picture next to it."""
    require(cf, copy, FIELDS)
    [slide] = meme_slides(copy)
    found = problems(slide) + caption_problems(copy["caption"])
    image = saved / str(copy["image"])
    if not found and not image.is_file():
        found.append(f"{image.name} is not in {saved}")
    if found:
        sys.exit(f"the slides of {copy['name']} do not work:\n" + "\n".join(found))
    return copy | {"hook_text": hook_text(copy["hook"]), "images": [image]}


def problems(slide: dict) -> list[str]:
    """The rules of the meme: those of its image block, with the setup named as copy.json names it
    (SETUP: the block calls it its title). A meme carries no facts: no research to check a figure
    against."""
    return CATALOG[slide["kind"]].problems_of(slide, Check("the image", {}, names=SETUP))


def _reel(post: dict) -> list[dict]:
    """The reel of a meme: the image, then the closing block of the brand pack, if it has one."""
    return [*meme_slides(post), *closing()]


# The image post is the meme alone: the carousel is one slide, without the closing.
MODEL = Model(
    name=FORMAT,
    carousel=meme_slides,
    reel=_reel,
    compose=compose,
    kinds=("image",),
    image=meme_image,
)
