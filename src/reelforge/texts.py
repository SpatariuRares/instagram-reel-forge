"""Le regole sui testi che valgono per tutti i blocchi (README, «I blocchi»): il tetto di parole di
ogni campo, le cifre solo dai fatti della ricerca, le fonti, e il tempo di leggere un testo nel
reel. I blocchi le usano nei loro controlli; non conoscono il catalogo."""

import re

# Il tetto di parole di ogni campo di una slide, uguale in tutti i blocchi che lo hanno.
MAX_WORDS = {"tag": 3, "label": 8, "text": 25, "question": 14, "title": 6, "caption": 12}
# Le emoji (e i loro modificatori): nelle grafiche l'emoji del settore è un adesivo a parte.
EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿️‍]+")
# Un hashtag, nella didascalia e tra quelli fissi del brand pack.
HASHTAG = re.compile(r"#\w+")
# Una cifra di un testo: 3, 1.200, 4,5.
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# I campi in cui una slide può scrivere una cifra.
FIGURE_FIELDS = ("tag", "value", "label", "text", "question", "title", "caption")
# Nel reel di una startup il gancio e «Chi è» restano quanto serve a leggerli: 3,5 parole al
# secondo, come la critica dei reel (.claude/skills/auxio-critica), mezzo secondo per l'entrata e
# mezzo per l'ultimo colpo (la risposta, il timbro della card).
HOOK_WORDS_PER_SECOND = 3.5


def hook_text(hook: str) -> str:
    """Il gancio senza le emoji: nelle grafiche l'emoji è un adesivo a parte."""
    return EMOJI.sub("", hook).strip()


def too_long(slide: dict, where: str, words: dict[str, int]) -> list[str]:
    """I campi della slide oltre il loro tetto di parole."""
    return [
        f"{where}: «{field}» oltre {limit} parole"
        for field, limit in words.items()
        if len(str(slide.get(field, "")).split()) > limit
    ]


def by_source(facts: list[dict]) -> dict[str, str]:
    """I fatti della ricerca per URL: quelli della stessa pagina insieme, così nessuno si perde
    dietro l'ultimo."""
    research: dict[str, str] = {}
    for fact in facts:
        research[fact["url"]] = f"{research.get(fact['url'], '')} {fact['fact']}".strip()
    return research


def unknown_numbers(slide: dict, research: dict[str, str]) -> list[str]:
    """Le cifre dei testi di una slide che non stanno nei fatti della ricerca: nel fatto della sua
    fonte o, se la slide non ne ha, in uno qualsiasi."""
    known = research.get(slide.get("source"), " ".join(research.values()))
    said = " ".join(
        [str(slide.get(field, "")) for field in FIGURE_FIELDS]
        + [row for _, row in slide.get("items", [])]
    )
    return [number for number in NUMBER.findall(said) if number not in known]


def reading_scene(text: str, bounds: tuple[float, float]) -> float:
    """Quanto resta in scena un testo del reel di una startup, al decimo di secondo."""
    low, high = bounds
    return min(max(round(len(text.split()) / HOOK_WORDS_PER_SECOND + 1, 1), low), high)
