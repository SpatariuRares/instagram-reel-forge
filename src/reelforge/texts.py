"""The text rules that hold for all blocks: the word limit of each field,
figures only from the research facts, the sources, and the time to read a text in the reel. The
blocks use them in their checks; they do not know the catalog. None of them depends on the content
language: words are split on spaces and figures match both «1.200» and «1,200»."""

import re
from collections.abc import Mapping

# The word limit of each field of a slide, the same in all the blocks that have it.
MAX_WORDS = {"tag": 3, "label": 8, "text": 25, "question": 14, "title": 6, "caption": 12}
# Emoji (and their modifiers): in the graphics the emoji of the topic is a separate sticker.
EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿️‍]+")
# A hashtag, in the caption and among the fixed ones of the brand pack.
HASHTAG = re.compile(r"#\w+")
# A figure of a text: 3, 1.200, 4,5.
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# The fields in which a slide can write a figure.
FIGURE_FIELDS = ("tag", "value", "label", "text", "question", "title", "caption")
# In the reel of a company the hook and the «who» scene stay as long as it takes to read them:
# 3.5 words per second, half a second for the entrance and half for the last beat (the answer,
# the stamp of the card).
HOOK_WORDS_PER_SECOND = 3.5


def hook_text(hook: str) -> str:
    """The hook without the emoji: in the graphics the emoji is a separate sticker."""
    return EMOJI.sub("", hook).strip()


def too_long(
    slide: dict, where: str, words: dict[str, int], names: Mapping[str, str] | None = None
) -> list[str]:
    """The fields of the slide over their word limit, each named as `names` calls it, if it
    does."""
    names = names or {}
    return [
        f"{where}: «{names.get(field, field)}» over {limit} words"
        for field, limit in words.items()
        if len(str(slide.get(field, "")).split()) > limit
    ]


def by_source(facts: list[dict]) -> dict[str, str]:
    """The research facts by URL: those of the same page together, so none gets lost behind the
    last one."""
    research: dict[str, str] = {}
    for fact in facts:
        research[fact["url"]] = f"{research.get(fact['url'], '')} {fact['fact']}".strip()
    return research


def unknown_numbers(slide: dict, research: dict[str, str]) -> list[str]:
    """The figures in the texts of a slide that are not in the research facts: in the fact of its
    source or, if the slide has none, in any of them."""
    known = research.get(slide.get("source"), " ".join(research.values()))
    said = " ".join(
        [str(slide.get(field, "")) for field in FIGURE_FIELDS]
        + [row for _, row in slide.get("items", [])]
    )
    return [number for number in NUMBER.findall(said) if number not in known]


def reading_scene(text: str, bounds: tuple[float, float]) -> float:
    """How long a text of the reel of a company stays on screen, to the tenth of a second."""
    low, high = bounds
    return min(max(round(len(text.split()) / HOOK_WORDS_PER_SECOND + 1, 1), low), high)
