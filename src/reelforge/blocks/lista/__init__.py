"""Lista: un titolo e da 3 a 5 righe, ognuna con la sua emoji, nella card. Solo nel carosello."""

from .. import Block, Check

ROWS = (3, 5)
ROW_WORDS = 8


def problems(slide: dict, check: Check) -> list[str]:
    rows = slide["items"]
    found = []
    if not ROWS[0] <= len(rows) <= ROWS[1]:
        found.append(f"{check.where}: {len(rows)} righe, ne servono da {ROWS[0]} a {ROWS[1]}")
    if any(len(row.split()) > ROW_WORDS for _, row in rows):
        found.append(f"{check.where}: una riga oltre {ROW_WORDS} parole")
    return found


BLOCK = Block(
    name="lista",
    themes=("chiaro", "tenue", "lime", "nero"),
    fields=("title", "items"),
    problems=problems,
)
