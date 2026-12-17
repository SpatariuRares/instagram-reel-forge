"""Immagine («image»): a full-width image (a meme, an illustration), with no card and no cut-out
presenter, with the title on one line above. Any lettering is already in the image: the block
shows only that. As the first slide of an explainer it is the cover, in place of `cover`: the
post tag (`tag_hook`) small, with the brand, and in the carousel the swipe hint at the bottom.
In the reel it stays 4 seconds, the time to look at it.
The image can be animated, a GIF or an MP4: in the carousel its slide becomes a video, the image
looping under the title; the stills (the reel, the standalone image) show its first frame."""

import html
import re

from reelforge.language import text
from reelforge.texts import too_long, unknown_numbers

from .. import (
    ILLUSTRATIONS,
    IMAGE_HAS_PRESENTER,
    SLOT,
    Block,
    Check,
    Fill,
    image_problems,
    shown_image,
    slot_html,
    with_theme,
)

# The title fits on one line, in the carousel and in the reel: at most 5 words and 20 characters.
WORDS = {"tag": 3, "title": 5}
TITLE_CHARS = 20
# Only the image, the title and the tag: no text, list, figure, caption or pose.
FIELDS = ("kind", "image", "title", "tag", IMAGE_HAS_PRESENTER)
SECONDS = 4
# The sample image of the fragments, and the swipe hint, which only the cover has.
SAMPLE = f"{ILLUSTRATIONS}/meme.png"
COVER_ONLY = re.compile(r"[ \t]*<!-- cover -->.*?<!-- /cover -->\n?", re.DOTALL)


def image_slide_problems(slide: dict, check: Check) -> list[str]:
    """The rules of an image: the file (`image`) and the title, on one line, the optional tag,
    figures in the title only from the research facts, and no other field: the lettering is in
    the image and so is the presenter, if any."""
    where = check.where
    missing = [check.name(name) for name in ("image", "title") if not slide.get(name)]
    if missing:
        return [f"{where}: {', '.join(missing)} missing"]
    problems = too_long(slide, where, WORDS, check.names) + image_problems(
        slide, where, animated=True
    )
    if len(slide["title"]) > TITLE_CHARS:
        title = check.name("title")
        problems.append(f"{where}: «{title}» over {TITLE_CHARS} characters, it does not fit a line")
    extra = [name for name in slide if name not in FIELDS]
    if extra:
        problems.append(
            f"{where}: «image» shows only the image and the title, without {', '.join(extra)}"
        )
    unknown = unknown_numbers(slide, check.research)
    if unknown:
        problems.append(f"{where}: {', '.join(unknown)} is not in the research facts")
    return problems


def fill(source: str, slide: dict, fill: Fill) -> str:
    """The image in the fragment, with the title and the background. The tag is the slide's or,
    on the cover, the post's (`tag_hook`, or the default one of the content language); without,
    there is none. The swipe hint only on the cover."""
    cover = slide.get("cover", False)
    tag = slide.get("tag") or (fill.post.get("tag_hook", text("tag_hook")) if cover else "")
    shown = dict(slide, tag=tag)
    source = SLOT.sub(lambda slot: slot_html(slot[1], shown, slot[2]), source)
    source = with_theme(source, slide).replace(
        SAMPLE, f"{ILLUSTRATIONS}/{html.escape(shown_image(slide['image']))}"
    )
    if cover:
        return source.replace("<!-- cover -->", "").replace("<!-- /cover -->", "")
    return COVER_ONLY.sub("", source)


BLOCK = Block(
    name="image",
    opens=True,
    check=image_slide_problems,
    fill=fill,
    seconds=lambda slide, post: SECONDS,
)
