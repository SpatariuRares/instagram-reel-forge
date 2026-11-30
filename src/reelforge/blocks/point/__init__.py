"""Punto («point»): a slide of an explainer. A tag, a title and the card with a single content (a
text, a list, a research figure or an illustration), with the presenter beside it in the carousel
and below it in the reel, in a pose or a half-length expression. In the reel it stays long enough
to be read.

The presenter options: the pose (`pose`), the side (`side`; if missing the model picks it) and
whether she is there (`presenter`, yes if missing). A slide shows her only once: an illustration
that already has her inside (`image_has_presenter`) wants `"presenter": false`."""

import re

from reelforge import brand
from reelforge.presenter import IMAGE, fixed_poses
from reelforge.texts import MAX_WORDS, too_long, unknown_numbers

from .. import IMAGE_HAS_PRESENTER, SLOT, Block, Check, Fill, image_problems, slot_html, with_theme

# A single content per slide: the illustration is a file of the post folder, generated and
# approved.
CONTENTS = ("text", "items", "value", "image")
FIGURE_CHARS = 6
WORDS = {field: MAX_WORDS[field] for field in ("tag", "title", "label", "caption")}
# In the reel one scene per point, as long as it takes to read it: one second for the entrance,
# then 6 words per second, from 4 to 9 seconds.
SCENE_LEAD = 1
WORDS_PER_SECOND = 6
SCENE_SECONDS = (4, 9)
# The field of a reel scene with which a model holds a point longer than the time to read it.
HOLD = "hold"
# The presenter to the right of the card or, with `side` «sinistra», to the left (the
# «explainer» model alternates them, if the slide does not pick).
LEFT = "sinistra"
SIDES = ("destra", LEFT)
# The presenter in the fragments, which a slide without her (`"presenter": false`) removes.
PRESENTER = {
    "carousel": re.compile(r'\n\s*<img [^>]*class="presenter"[^>]*>'),
    "reel": re.compile(r'\n\s*<div [^>]*class="presenter"[^>]*><img [^>]*></div>'),
}


def has_presenter(slide: dict) -> bool:
    """Whether the slide shows the cut-out presenter: yes, if the brand pack has one and the slide
    does not say `"presenter": false`."""
    return brand.current().presenter is not None and slide.get("presenter", True) is not False


def reading_seconds(slide: dict) -> int:
    """The time to read a point, in whole seconds."""
    fields = ("text", "value", "label", "caption")
    said = [slide["title"], *(str(slide.get(field, "")) for field in fields)]
    words = len(" ".join([*said, *(row for _, row in slide.get("items", []))]).split())
    return round(SCENE_LEAD + words / WORDS_PER_SECOND)


def scene_seconds(slide: dict) -> int:
    """How long a point stays on screen in the reel: the time to read it, from 4 to 9 seconds, or
    longer when the model holds it (`hold`, in whole seconds: the news-recap model shares its 60
    seconds among the news items), never shorter than the time to read it."""
    low, high = SCENE_SECONDS
    return max(min(max(reading_seconds(slide), low), high), int(slide.get(HOLD, 0)))


def point_problems(slide: dict, check: Check) -> list[str]:
    """The rules of a point: tag, title and pose (if the presenter is there), then a single
    content (`text`, `items`, the figure `value` with `label` and `source`, or the illustration
    `image` with the optional `caption`); the word limit, figures only from the research facts,
    the time to read it in the reel, the presenter options, shown only once, and a pose that
    exists, not the cover and closing ones nor the one of the point before."""
    where = check.where
    shown = has_presenter(slide)
    required = ("tag", "title", "pose") if shown else ("tag", "title")
    missing = [name for name in required if not slide.get(name)]
    contents = [name for name in CONTENTS if name in slide]
    if len(contents) != 1:
        missing.append("a single content among text, items, value and image")
    elif contents == ["value"]:
        missing += [name for name in ("label", "source") if not slide.get(name)]
    if missing:
        return [f"{where}: {', '.join(missing)} missing"]
    problems = too_long(slide, where, WORDS) + presenter_problems(slide, where)
    if "image" in slide:
        problems += image_problems(slide, where)
    if "value" in slide and len(slide["value"]) > FIGURE_CHARS:
        problems.append(f"{where}: «value» over {FIGURE_CHARS} characters")
    if "source" in slide and slide["source"] not in check.research:
        return [*problems, f"{where}: the source is not among the research facts in facts.json"]
    unknown = unknown_numbers(slide, check.research)
    if unknown:
        problems.append(f"{where}: {', '.join(unknown)} is not in the research facts")
    if reading_seconds(slide) > SCENE_SECONDS[1]:
        problems.append(f"{where}: in the reel it cannot be read in {SCENE_SECONDS[1]} seconds")
    presenter = brand.current().presenter
    if presenter is None and "pose" in slide:
        problems.append(f"{where}: the brand pack has no presenter, remove «pose»")
    if not shown:
        return problems
    if slide["pose"] in fixed_poses(presenter):
        problems.append(f"{where}: «{slide['pose']}» belongs to the cover and the closing")
    elif slide["pose"] not in presenter.poses + presenter.expressions:
        problems.append(f"{where}: «{slide['pose']}» is neither a pose nor an expression")
    if check.previous and slide["pose"] == check.previous.get("pose"):
        problems.append(f"{where}: the same pose as the slide before")
    return problems


def presenter_problems(slide: dict, where: str) -> list[str]:
    """The presenter options: `presenter` true or false, `side` one of the two sides, and never
    twice in the slide, cut out beside the card and inside the illustration."""
    problems = []
    if slide.get("presenter", True) not in (True, False):
        problems.append(f"{where}: «presenter» is true or false")
    if "side" in slide and slide["side"] not in SIDES:
        problems.append(f"{where}: «side» is {' or '.join(SIDES)}")
    if slide.get(IMAGE_HAS_PRESENTER) and "image" not in slide:
        problems.append(f"{where}: «{IMAGE_HAS_PRESENTER}» only works with «image»")
    elif slide.get(IMAGE_HAS_PRESENTER) and has_presenter(slide):
        problems.append(
            f"{where}: the presenter is already in the image and a slide shows her only once: "
            'write "presenter": false'
        )
    return problems


def fill(source: str, slide: dict, fill: Fill) -> str:
    """The point in the fragment: the texts, the background, the pose and the side of the
    presenter; a half-length expression sits below the card in the carousel and on the bottom
    edge in the reel. Without the presenter the card takes the whole width."""
    source = SLOT.sub(lambda slot: slot_html(slot[1], slide, slot[2]), source)
    source = with_theme(source, slide)
    if not has_presenter(slide):
        return PRESENTER[fill.format].sub("", source, count=1)
    source = IMAGE.sub(f"assets/presenter/{slide['pose']}.png", source, count=1)
    left, bust = slide.get("side") == LEFT, slide["pose"] in brand.current().presenter.expressions
    if fill.format == "carousel":
        stage = f"stage{' stage--left' if left else ''}{' stage--bust' if bust else ''}"
        return source.replace('class="stage"', f'class="{stage}"')
    presenter = f"presenter{' presenter--left' if left else ''}{' presenter--bust' if bust else ''}"
    return source.replace('class="presenter"', f'class="{presenter}"')


BLOCK = Block(
    name="point",
    check=point_problems,
    fill=fill,
    seconds=lambda slide, post: scene_seconds(slide),
)
