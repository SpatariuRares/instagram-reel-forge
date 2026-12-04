"""The texts and facts of a post: facts.json from the source of its type (facts.py), copy.json
written with the skill, and the post composed from both by its model (models/), with the
caption. Only what every model shares lives here: composing a post (composed) and the creative
summary; the fields, compose step and problems of each model live in its module."""

import json
from pathlib import Path

from . import brand
from .models import EXPLAINER, Model, all_models, model_of
from .paths import post_folder
from .presenter import outfit_of
from .texts import hook_text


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
        "outfit": outfit_of(post, brand.current().presenter),
        "slides": slide_kinds(post, resolved, carousel_optional=carousel_optional),
    }


__all__ = ["EXPLAINER"]
