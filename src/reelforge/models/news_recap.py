"""The news-recap model (`"format": "news-recap"`): the slides of an explainer whose slides are
the news items of copy.json (`news`, ITEMS of them), each a headline, one line and its source.
Carousel and reel are the same sequence: the reel is as long as its news, each item staying for
its own reading time, like any point.

Its rules live here: its fields in copy.json (FIELDS, ITEM_FIELDS), how many news items it has
(ITEMS, next to the checks that enforce it) and how it composes (compose), with the rules of the
explainer's slides (model.with_slides)."""

import sys
from pathlib import Path
from urllib.parse import urlsplit

from . import explainer
from .model import Model, explained, require, with_slides

FORMAT = "news-recap"
# How many news items a recap has, at least and at most: a week's best.
ITEMS = (3, 5)
# A news recap is built like an explainer, with the news items (`news`) in place of `slides`.
FIELDS = ("name", "hook", "emoji", "news", "caption")
# What every news item has: the headline, one line, and its source among the research facts
# (which the point block checks, as for any point with a source).
ITEM_FIELDS = ("headline", "line", "source")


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


def compose(cf: str, saved: Path, copy: dict) -> dict:
    """A news recap, from its folder `saved`: ITEMS news items, each with its ITEM_FIELDS, whose
    slides follow the rules of the explainer's."""
    require(cf, copy, FIELDS)
    low, high = ITEMS
    news = copy["news"]
    if not isinstance(news, list):
        sys.exit(f"copy.json of {cf}: «news» is not a list of news items")
    if not low <= (count := len(news)) <= high:
        sys.exit(
            f"copy.json of {cf}: «news» has {count} news items, a news recap has {low} to {high}"
        )
    if found := problems(news):
        sys.exit("\n".join(f"copy.json of {cf}: {problem}" for problem in found))
    return with_slides(MODEL, saved, copy, [news_slide(item) for item in news], None)


def problems(news: list) -> list[str]:
    """The rules of the news items before they become slides: each one an object with its
    ITEM_FIELDS, the source a text."""
    found = []
    for n, item in enumerate(news, start=1):
        if not isinstance(item, dict):
            found.append(f"news {n}: not a news item (an object)")
            continue
        where = f"news {n} ({item.get('headline', '')})"
        if missing := [f"«{field}»" for field in ITEM_FIELDS if not item.get(field)]:
            found.append(
                f"{where}: {', '.join(missing)} missing, every news item has a headline, one "
                "line and its source in facts.json"
            )
        elif not isinstance(item["source"], str):
            found.append(
                f"{where}: «source» is not a text, every news item has its source, the URL of a "
                "research fact in facts.json"
            )
    return found


MODEL = Model(
    name=FORMAT,
    carousel=recapped,
    reel=recapped,
    compose=compose,
    kinds=explainer.MODEL.kinds,
    music_after_cuts=True,
)
