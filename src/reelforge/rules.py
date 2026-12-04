"""The rules the engine checks before composing that are not about one model: those of each
slide come from its block (reelforge/blocks/), those of a model from its module (models/, such as
the explainer's slides and reel length) or from the brand pack; here those of the meme (its
image), the neighbouring backgrounds, the caption, the slide limit and the reel cover. Each one
stops with the list of those that do not hold."""

from reelforge.blocks import CATALOG, THEME_CLASSES, Check

from . import brand_texts
from .texts import EMOJI, HASHTAG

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
