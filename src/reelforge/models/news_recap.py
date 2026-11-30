"""The news-recap model (`"format": "news-recap"`): the slides of an explainer whose slides are
the 3 to 5 news items of copy.json (`news`), each a headline, one line and its source. In the reel
the news items share the time the cover and the closing leave of about 60 seconds (SECONDS)."""

from pathlib import Path
from urllib.parse import urlsplit

from reelforge.blocks import CATALOG
from reelforge.blocks.point import HOLD

from . import explainer
from .model import Model, explained

FORMAT = "news-recap"
# How long the reel of a news recap lasts, at most: the news items share what the cover and the
# closing leave, in whole seconds, so the reel ends within a few seconds of it.
SECONDS = 60


def news_slide(item: dict) -> dict:
    """The slide of a news item: a point with the headline as title, the line as text and the
    source (always a point: a news item picks no other block), tagged with the site of the
    source unless the item picks its own tag."""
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


def _reel(post: dict) -> list[dict]:
    """The reel of a news recap: the slides of the carousel, each news item held for an equal
    share of the SECONDS the cover and the closing leave, in whole seconds (a point is never
    shorter than the time to read it)."""
    count = len(post.get("news", []))
    cover, *rest = recapped(post)
    items, ends = rest[:count], [cover, *rest[count:]]
    if not items:
        return [cover, *rest]
    fixed = sum(CATALOG[scene["kind"]].seconds(scene, post) for scene in ends)
    hold = int((SECONDS - fixed) // count)
    return [cover, *({**item, HOLD: hold} for item in items), *rest[count:]]


def _compose(cf: str, folder: Path, copy: dict) -> dict:
    # The news-recap rules read the models package: imported only when needed.
    from ..content import news_recap

    return news_recap(cf, folder, copy)


MODEL = Model(
    name=FORMAT,
    carousel=recapped,
    reel=_reel,
    compose=_compose,
    kinds=explainer.MODEL.kinds,
    music_after_cuts=True,
)
