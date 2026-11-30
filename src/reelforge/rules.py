"""The rules the engine checks before composing: those of each
slide come from its block (reelforge/blocks/), here those of the explainer and of the promo and
news-recap models (the blocks, the reel length but for a news recap), of the meme (its image),
the neighbouring backgrounds and the caption; the rules of a brand pack model live in the brand
pack. Each one stops with the list of those that do not hold."""

from reelforge.blocks import CATALOG, RENAMED_BLOCKS, THEME_CLASSES, Check, renamed_block

from . import brand_texts
from .models import EXPLAINER_MODEL, POINT
from .texts import EMOJI, HASHTAG, by_source

MAX_SLIDES = 10  # the Instagram limit for a carousel
# The Instagram limits for the caption: beyond them, the post does not go out.
MAX_CAPTION_CHARS = 2200
MAX_HASHTAGS = 30
# The wipe between two scenes of the reel: it crosses the screen in WIPE seconds and covers it all
# halfway, on the cut, so it enters half a WIPE before the end of the scene.
WIPE = 0.5
# The reel cover (`cover` of the manifest, Meta's `thumb_offset`): the last instant of the first
# scene before the wipe, with a frame and a half of margin. There the hook is all on screen, as in
# the cover of the post: the question from the first frame, the answer within 2 seconds, the
# sticker from 2.2. Earlier the answer may be missing, later the wipe covers it.
COVER_MARGIN = 0.05
# The setup of a meme is the title of its image block: the messages call it as copy.json does.
SETUP = {"title": "setup"}


def explainer_problems(slides: list[dict], facts: list[dict], max_seconds: int | None) -> list[str]:
    """The rules of the «explainer» model, and of the promo and news-recap models built like it:
    each slide a block among its own (a point, if it does not pick one), with the block's rules
    (never the same pose twice in a row), then the whole reel within `max_seconds` (the
    `reel_seconds` of copy.json; None, for a news recap, as long as its news)."""
    research = by_source(facts)
    problems = []
    for n, slide in enumerate(slides, start=1):
        where = f"slide {n} ({slide.get('title', '')})"
        kind = slide.get("kind", POINT)
        if kind not in EXPLAINER_MODEL.kinds:
            if kind in RENAMED_BLOCKS:
                problems.append(f"{where}: unknown kind «{kind}»: {renamed_block(kind)}")
            else:
                problems.append(
                    f"{where}: unknown kind «{kind}», they are {', '.join(EXPLAINER_MODEL.kinds)}"
                )
            continue
        previous = slides[n - 2] if n > 1 else None
        problems += CATALOG[kind].problems_of(slide, Check(where, research, previous=previous))
    if max_seconds is None or problems:
        return problems
    if (seconds := reel_seconds(slides)) > max_seconds:
        problems.append(
            f"the reel lasts {seconds} seconds, more than the {max_seconds} of reel_seconds: "
            "shorten the texts or remove a slide"
        )
    return problems


def meme_problems(slide: dict) -> list[str]:
    """The rules of the «meme» model: those of its image block, with the setup named as copy.json
    names it (SETUP: the block calls it its title). A meme carries no facts: no research to check
    a figure against."""
    return CATALOG[slide["kind"]].problems_of(slide, Check("the image", {}, names=SETUP))


def slide_themes(slides: list[dict]) -> list[str]:
    """The background of each slide: the one of copy.json, the fixed one of the block or the first
    of its preferred ones that differs from the slide before and the slide after."""
    themes: list[str] = []
    for n, slide in enumerate(slides):
        theme = slide.get("theme") or CATALOG[slide["kind"]].theme
        if theme is None:
            after = slides[n + 1] if n + 1 < len(slides) else {}
            taken = {
                themes[-1] if themes else None,
                after.get("theme") or (CATALOG[after["kind"]].theme if after else None),
            }
            theme = next(t for t in CATALOG[slide["kind"]].themes if t not in taken)
        themes.append(theme)
    return themes


def reel_seconds(slides: list[dict]) -> int:
    """How long the reel of the explainer lasts: the cover (or the image that makes it), one scene
    per slide and the closing."""
    return EXPLAINER_MODEL.reel_seconds({"slides": slides})


def cover_ms(first_scene: float) -> int:
    """The moment of the reel cover, in milliseconds, with the first scene (the hook of a company,
    the cover of an explainer) lasting `first_scene` seconds."""
    return round((first_scene - WIPE / 2 - COVER_MARGIN) * 1000)


def stale(text: str) -> list[str]:
    """The phrases to avoid of the brand pack (`texts.avoid`) the text contains, ignoring case.
    The caption looks for them (caption_problems) and so does the test of the fixed texts of the
    blocks."""
    return [phrase for phrase in brand_texts.project().avoid if phrase in text.lower()]


def caption_problems(caption: str, facts: dict | None = None) -> list[str]:
    """Why the caption cannot go out: empty, too long or with too many hashtags for Instagram, a
    phrase to avoid, an emoji if the brand pack wants none, and the extra rules of the brand pack
    on the facts of the post (`facts`, facts.json; none for a text without a post)."""
    if not caption.strip():
        return ["the caption is empty"]
    texts = brand_texts.project()
    problems = [f"the caption says «{phrase}», to avoid" for phrase in stale(caption)]
    if not texts.emoji and (found := EMOJI.findall(caption)):
        problems.append(f"the caption has emoji ({' '.join(found)}), the brand pack does not")
    if len(caption) > MAX_CAPTION_CHARS:
        problems.append(
            f"the caption has {len(caption)} characters, more than {MAX_CAPTION_CHARS} (the "
            "Instagram limit)"
        )
    if (tags := len(HASHTAG.findall(caption))) > MAX_HASHTAGS:
        problems.append(
            f"the caption has {tags} hashtags, more than {MAX_HASHTAGS} (the Instagram limit)"
        )
    return problems + texts.caption_problems(caption, facts or {})


__all__ = ["THEME_CLASSES"]
