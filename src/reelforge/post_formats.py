"""The formats of one post: the one rule check, fill, render and handoff share. copy.json may say
which formats the post needs (`"formats": ["carousel"]`); without the field the post inherits
the formats of the page (`page.formats` of reelforge.toml, or those of its preset). A field that
is not a list, is empty, names an unknown format or repeats one stops with the reason.

An explicit piece (`render <post> reel`) is still rendered on request: this rule only decides
what the post is made of by default and what it needs to be ready."""

import json
from collections.abc import Mapping
from pathlib import Path

from . import config
from .page_types import FORMATS
from .paths import post_folder

FIELD = "formats"


class FormatsError(ValueError):
    """The `formats` field of copy.json is not a usable list: the message says why."""


def of(copy: Mapping, page: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """The formats of the post with copy.json (or its composed post) `copy`: its own, checked, or
    without the field those of the page (`page`, the project's page.formats without)."""
    if FIELD not in copy:
        return tuple(config.project().formats if page is None else page)
    found = copy[FIELD]
    known = ", ".join(FORMATS)
    if not isinstance(found, list) or not all(isinstance(item, str) for item in found):
        raise FormatsError(f"formats in copy.json is a list of formats among {known}")
    if not found:
        raise FormatsError(
            "formats in copy.json is empty: leave it out to use page.formats, or name at least "
            f"one of {known}"
        )
    if unknown := [item for item in found if item not in FORMATS]:
        raise FormatsError(
            f"formats in copy.json has unknown formats: {', '.join(unknown)} (known: {known})"
        )
    if repeated := sorted({item for item in found if found.count(item) > 1}):
        raise FormatsError(
            f"formats in copy.json repeats {', '.join(repeated)}: name each of {known} once"
        )
    return tuple(found)


def of_folder(folder: Path) -> tuple[str, ...]:
    """The formats of the post whose copy.json is in `folder`."""
    return of(json.loads((folder / "copy.json").read_text()))


def required(cf: str, content: Path | None = None) -> tuple[str, ...]:
    """The formats of post `cf` in `content`, for the commands: stops with `<cf>: <reason>` on a
    wrong field."""
    try:
        return of_folder(post_folder(cf, content))
    except FormatsError as error:
        raise SystemExit(f"{cf}: {error}") from None
