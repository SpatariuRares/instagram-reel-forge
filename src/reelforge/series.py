"""The editorial series of one post: optional metadata of copy.json (`"series": "Toolbox"`) that
groups posts into the project's recurring series, whatever their model or formats. The project
owns the names; the Engine only checks the field is a nonblank string, keeps it when a text
variant is picked and hands it to the publishing apps in the Handoff. The blind reader never sees
it, so changing it alone never asks for a new reading."""

from collections.abc import Mapping

FIELD = "series"


class SeriesError(ValueError):
    """The `series` field of copy.json is not a nonblank string: the message says why."""


def of(copy: Mapping) -> str | None:
    """The series of the post with copy.json `copy`, or None without the field."""
    if FIELD not in copy:
        return None
    found = copy[FIELD]
    if not isinstance(found, str) or not found.strip():
        raise SeriesError(
            "series in copy.json is the name of the post's series, a nonblank string: leave it "
            "out for a post outside any series"
        )
    return found


def kept(draft: str | None, variant: str | None) -> tuple[str | None, str | None]:
    """The series of a post whose draft has `draft` once a text variant with `variant` is picked:
    the draft's, or the variant's when the draft has none; with the note to print when the two
    differ."""
    if draft is None:
        return variant, None
    if variant is not None and variant != draft:
        return draft, f"the series «{draft}» of the draft is kept, not «{variant}» of the variant"
    return draft, None
