"""Numero («number»): a research figure, huge, with what it counts and its source. Carousel
only."""

from .. import Block, Check, Fill, standard_fill

# The figure fits on one line: at most 6 characters.
FIGURE_CHARS = 6


def figure_size(slide: dict) -> int:
    """The longer the figure, the smaller it is, always on one line."""
    return {1: 460, 2: 460, 3: 420, 4: 340}.get(len(slide["value"]), 270)


def problems(slide: dict, check: Check) -> list[str]:
    if len(slide["value"]) > FIGURE_CHARS:
        return [f"{check.where}: «value» over {FIGURE_CHARS} characters"]
    return []


def fill(source: str, slide: dict, fill: Fill) -> str:
    source = standard_fill(source, slide, fill)
    return source.replace("--figure-size: 420px", f"--figure-size: {figure_size(slide)}px")


BLOCK = Block(
    name="numero",
    themes=("nero", "lime", "tenue", "chiaro"),
    fields=("value", "label", "source"),
    problems=problems,
    fill=fill,
)
