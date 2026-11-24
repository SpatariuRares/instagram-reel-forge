"""Lista («list»): a title and 3 to 5 rows, each with its emoji, in the card. Carousel only."""

from .. import Block, Check

ROWS = (3, 5)
ROW_WORDS = 8


def problems(slide: dict, check: Check) -> list[str]:
    rows = slide["items"]
    found = []
    if not ROWS[0] <= len(rows) <= ROWS[1]:
        found.append(f"{check.where}: {len(rows)} rows, it needs {ROWS[0]} to {ROWS[1]}")
    if any(len(row.split()) > ROW_WORDS for _, row in rows):
        found.append(f"{check.where}: a row over {ROW_WORDS} words")
    return found


BLOCK = Block(
    name="lista",
    themes=("chiaro", "tenue", "lime", "nero"),
    fields=("title", "items"),
    problems=problems,
)
