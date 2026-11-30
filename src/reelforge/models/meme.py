"""The meme model (`"format": "meme"`): one image, the picture of copy.json with the setup above
it. The image post is the meme alone; the reel adds the closing block."""

from pathlib import Path

from .model import Model, closing

FORMAT = "meme"


def meme_image(post: dict) -> dict:
    """The slide of a meme: one image (`image`), the picture of copy.json with the setup on the
    line above it; the punchline is the hook, in the lettering of the picture."""
    return {"kind": "image", "image": post.get("image", ""), "title": post.get("setup", "")}


def meme_slides(post: dict) -> list[dict]:
    return [meme_image(post)]


def _compose(cf: str, folder: Path, copy: dict) -> dict:
    # The meme rules read the models package: imported only when needed.
    from ..content import meme

    return meme(cf, folder, copy)


def _reel(post: dict) -> list[dict]:
    """The reel of a meme: the image, then the closing block of the brand pack, if it has one."""
    return [*meme_slides(post), *closing()]


# The image post is the meme alone: the carousel is one slide, without the closing.
MODEL = Model(
    name=FORMAT,
    carousel=meme_slides,
    reel=_reel,
    compose=_compose,
    kinds=("image",),
    image=meme_image,
)
