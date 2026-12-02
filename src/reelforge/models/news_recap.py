"""The news-recap model (`"format": "news-recap"`): the slides of an explainer whose slides are
the news items of copy.json (`news`, ITEMS of them), each a headline, one line and its source.
Carousel and reel are the same sequence: the reel is as long as its news, each item staying for
its own reading time, like any point."""

from pathlib import Path
from urllib.parse import urlsplit

from . import explainer
from .model import Model, explained

FORMAT = "news-recap"
# How many news items a recap has, at least and at most: a week's best.
ITEMS = (3, 5)


def news_slide(item: dict) -> dict:
    """The slide of a news item: a point with the headline as title, the line as text and the
    source (always a point: a news item picks no other block), tagged with the site of the source
    unless the item picks its own tag: a news item is a headline, one line and its source."""
    slide = {key: value for key, value in item.items() if key not in ("headline", "line", "kind")}
    site = urlsplit(str(item.get("source", ""))).hostname or ""
    return {
        "tag": site.removeprefix("www."),
        **slide,
        "title": item.get("headline", ""),
        "text": item.get("line", ""),
    }


def recapped(post: dict) -> list[dict]:
    """The slides of a news recap: the cover, one per news item, then the closing block."""
    return explained(post | {"slides": [news_slide(item) for item in post.get("news", [])]})


def _compose(cf: str, folder: Path, copy: dict) -> dict:
    # The news-recap rules read the models package: imported only when needed.
    from ..content import news_recap

    return news_recap(cf, folder, copy)


MODEL = Model(
    name=FORMAT,
    carousel=recapped,
    reel=recapped,
    compose=_compose,
    kinds=explainer.MODEL.kinds,
    music_after_cuts=True,
)
