"""Numero: una cifra della ricerca, enorme, con cosa conta e la sua fonte. Solo nel carosello."""

from .. import Block, Check, Fill, standard_fill

# La cifra sta su una riga: al più 6 caratteri.
FIGURE_CHARS = 6


def figure_size(slide: dict) -> int:
    """La cifra più piccola quanto più è lunga, sempre su una riga."""
    return {1: 460, 2: 460, 3: 420, 4: 340}.get(len(slide["value"]), 270)


def problems(slide: dict, check: Check) -> list[str]:
    if len(slide["value"]) > FIGURE_CHARS:
        return [f"{check.where}: «value» oltre {FIGURE_CHARS} caratteri"]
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
