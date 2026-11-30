"""The texts and facts of a post: facts.json from the source of its type (facts.py), copy.json
written with the skill, and the post composed from both by its model (models/), with the
caption."""

import json
import sys
from pathlib import Path

from . import brand
from .models import (
    EXPLAINER,
    PROMO_PARTS,
    Model,
    all_models,
    meme_slides,
    model_of,
    news_slide,
)
from .models.news_recap import SECONDS as NEWS_RECAP_SECONDS
from .paths import post_folder
from .rules import caption_problems, explainer_problems, meme_problems
from .texts import by_source, hook_text

# An explainer (`"format": "explainer"`) is not about a company: facts.json has only the research
# (`research`), the model is «explainer» (models/explainer.py), and copy.json has the rest, with
# the sources in the caption.
EXPLAINER_FIELDS = ("name", "hook", "emoji", "slides", "caption", "reel_seconds")
# A meme (`"format": "meme"`) has no facts either: the setup, the punchline (the hook) and the
# picture that carries them, in copy.json, the model «meme» (models/meme.py).
MEME_FIELDS = ("name", "setup", "hook", "image", "caption")

# A promotional post (`"format": "promo"`) is built like an explainer, with the offer, the proof
# and the call to action in place of `slides`: the model is «promo» (models/promo.py).
PROMO_FIELDS = ("name", "hook", "emoji", *PROMO_PARTS, "caption", "reel_seconds")
# A news recap (`"format": "news-recap"`) is built like an explainer, with the news items
# (`news`) in place of `slides`: the model is «news-recap» (models/news_recap.py).
NEWS_RECAP_FIELDS = ("name", "hook", "emoji", "news", "caption")
# How many news items a recap has: a week's best, short enough for one reel.
NEWS_ITEMS = (3, 5)
# What every news item has: the headline, one line, and its source among the research facts.
NEWS_ITEM_FIELDS = ("headline", "line", "source")


def first_scene(copy: dict | None) -> float:
    """How long the first scene of the reel lasts, in seconds, from copy.json (even uncomposed):
    the block of the first scene of its model says it (Model.first_scene), the same as the render.
    The queue cover uses it. Without copy.json (None: a day the calendar does not have) the
    shortest among the models, which fits every reel."""
    if copy is None:
        return min(model.first_scene({}) for model in all_models())
    return model_of(copy).first_scene(copy)


def composed(cf: str, folder: Path | None = None, copy: dict | None = None) -> dict:
    """copy.json completed by its model with the facts, both in the post folder (`post_folder`,
    in `folder` or, without, in the project content): the variables of the models and the
    caption. With `copy`, that one in place of copy.json: the studio checks a caption before
    writing it."""
    saved = post_folder(cf, folder)
    if copy is None:
        return composed_in(cf, saved)
    return model_of(copy).compose(cf, saved, copy)


def composed_in(cf: str, folder: Path) -> dict:
    """Compose post `cf` directly from its known `folder`, avoiding state-order ambiguity."""
    copy = json.loads((folder / "copy.json").read_text())
    return model_of(copy).compose(cf, folder, copy)


def outfit_of(post: dict) -> str | None:
    """Outfit name for `post`, falling back to the presenter's base outfit or None."""
    if outfit := post.get("outfit"):
        return outfit
    presenter = brand.current().presenter
    return presenter.base_outfit if presenter else None


def slide_kinds(post: dict, model: Model, *, carousel_optional: bool = False) -> list[str]:
    """Ordered carousel block names, empty when the optional carousel is unavailable."""
    try:
        return [slide["kind"] for slide in model.carousel(post)]
    except KeyError, IndexError:
        return []
    except ValueError:
        if not carousel_optional:
            raise
        return []


def creative_summary(
    post: dict, model: Model | None = None, *, carousel_optional: bool = False
) -> dict:
    """Model name, composed hook, outfit and slide kinds shared by Handoff and report."""
    resolved = model_of(post) if model is None else model
    return {
        "model": resolved.name,
        "hook": post.get("hook_text") or hook_text(str(post.get("hook") or "")),
        "outfit": outfit_of(post),
        "slides": slide_kinds(post, resolved, carousel_optional=carousel_optional),
    }


def explainer(cf: str, saved: Path, copy: dict) -> dict:
    """An explainer, from its folder `saved`: it already has everything in copy.json; the facts
    are only the research, if any."""
    _require(cf, copy, EXPLAINER_FIELDS)
    return _with_slides(saved, copy, copy["slides"])


def promo(cf: str, saved: Path, copy: dict) -> dict:
    """A promotional post, from its folder `saved`: like an explainer, its offer, proof and call
    to action are slides with the rules of the explainer's, so the figures and the source of the
    proof must be among the research facts."""
    _require(cf, copy, PROMO_FIELDS)
    if wrong := [part for part in PROMO_PARTS if not isinstance(copy[part], dict)]:
        sys.exit(f"copy.json of {cf}: {', '.join(wrong)} is not a slide (an object)")
    return _with_slides(saved, copy, [copy[part] for part in PROMO_PARTS])


def news_recap(cf: str, saved: Path, copy: dict) -> dict:
    """A news recap, from its folder `saved`: its news items are slides with the rules of the
    explainer's."""
    _require(cf, copy, NEWS_RECAP_FIELDS)
    low, high = NEWS_ITEMS
    news = copy["news"]
    if not isinstance(news, list):
        sys.exit(f"copy.json of {cf}: «news» is not a list of news items")
    if not low <= (count := len(news)) <= high:
        sys.exit(
            f"copy.json of {cf}: «news» has {count} news items, a news recap has {low} to {high}"
        )
    research = by_source(_facts(saved).get("research", []))
    problems = []
    for n, item in enumerate(news, start=1):
        if not isinstance(item, dict):
            problems.append(f"news {n}: not a news item (an object)")
            continue
        where = f"news {n} ({item.get('headline', '')})"
        if missing := [f"«{field}»" for field in NEWS_ITEM_FIELDS if not item.get(field)]:
            problems.append(
                f"{where}: {', '.join(missing)} missing, every news item has a headline, one "
                "line and its source in facts.json"
            )
        elif item["source"] not in research:
            problems.append(f"{where}: «source» is not among the research facts in facts.json")
    if problems:
        sys.exit("\n".join(f"copy.json of {cf}: {problem}" for problem in problems))
    return _with_slides(saved, copy, [news_slide(item) for item in news], NEWS_RECAP_SECONDS)


def _require(cf: str, copy: dict, fields: tuple[str, ...]) -> None:
    """Stops if copy.json lacks one of `fields`, naming them."""
    missing = [field for field in fields if not copy.get(field)]
    if missing:
        sys.exit(f"copy.json of {cf} without {', '.join(missing)}")


def _facts(saved: Path) -> dict:
    """facts.json of the post folder `saved`, empty without one."""
    known = saved / "facts.json"
    return json.loads(known.read_text()) if known.exists() else {}


def _with_slides(
    saved: Path, copy: dict, slides: list[dict], max_seconds: int | None = None
) -> dict:
    """copy.json composed with the research of facts.json, if any, once its `slides`, the reel
    length and the caption follow the rules of the explainer."""
    found = _facts(saved)
    research = found.get("research", [])
    if max_seconds is None:
        max_seconds = copy["reel_seconds"]
    problems = explainer_problems(slides, research, max_seconds)
    problems += caption_problems(copy["caption"], found)
    # The approved illustrations sit next to copy.json, where the render copies them from.
    images = [saved / str(slide["image"]) for slide in slides if "image" in slide]
    problems += [f"{image.name} is not in {saved}" for image in images if not image.is_file()]
    if problems:
        sys.exit(f"the slides of {copy['name']} do not work:\n" + "\n".join(problems))
    return copy | {"research": research, "hook_text": hook_text(copy["hook"]), "images": images}


def meme(cf: str, saved: Path, copy: dict) -> dict:
    """A meme, from its folder `saved`: everything is in copy.json, the picture next to it."""
    _require(cf, copy, MEME_FIELDS)
    [slide] = meme_slides(copy)
    problems = meme_problems(slide) + caption_problems(copy["caption"])
    image = saved / str(copy["image"])
    if not problems and not image.is_file():
        problems.append(f"{image.name} is not in {saved}")
    if problems:
        sys.exit(f"the slides of {copy['name']} do not work:\n" + "\n".join(problems))
    return copy | {"hook_text": hook_text(copy["hook"]), "images": [image]}


__all__ = ["EXPLAINER"]
