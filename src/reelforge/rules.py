"""Le regole che build.py controlla prima di comporre (README, «I blocchi» e «I modelli»): quelle
di ogni slide le dà il suo blocco (social/blocks/), qui quelle dei due modelli, cioè l'ordine delle
slide, quante, i fondi vicini e la durata del reel. Ognuna si ferma con l'elenco di quelle che non
tornano."""

import itertools
import sys

from blocks import CATALOG, THEME_CLASSES, Check

from . import brand_texts
from .models import DEFAULT_SLIDES, POINT, SPIEGAZIONE, STARTUP
from .texts import EMOJI, HASHTAG, by_source

MAX_SLIDES = 10  # il limite di Instagram per un carosello
# I limiti di Instagram per la didascalia: oltre, il post non esce.
MAX_CAPTION_CHARS = 2200
MAX_HASHTAGS = 30
# La tendina tra due scene del reel: attraversa lo schermo in WIPE secondi ed è tutta sopra a
# metà, sul taglio, quindi entra mezzo WIPE prima della fine della scena.
WIPE = 0.5
# La copertina del reel (`cover` del manifesto, il `thumb_offset` di Meta): l'ultimo istante della
# prima scena prima della tendina, con un fotogramma e mezzo di margine. Lì il gancio è tutto sullo
# schermo, come nella copertina del post: la domanda dal primo fotogramma, la risposta e la città
# entro 2 secondi, l'adesivo da 2,2. Prima la risposta può mancare, dopo la tendina lo copre.
COVER_MARGIN = 0.05


def slides_of(post: dict) -> list[dict]:
    """Le slide del post su una startup da copy.json (o la sequenza di sempre), ognuna col suo
    fondo. Si ferma con l'elenco delle regole che non rispetta."""
    slides = [dict(slide) for slide in post.get("slides", DEFAULT_SLIDES)]
    problems = slide_problems(slides, post)
    if not problems:
        themes = slide_themes(slides)
        problems = [
            f"slide {n} e {n + 1}: tutte e due su «{theme}»"
            for n, (theme, following) in enumerate(itertools.pairwise(themes), start=1)
            if theme == following
        ]
        for slide, theme in zip(slides, themes, strict=True):
            slide["theme"] = theme
    if problems:
        sys.exit(f"le slide di {post['name']} non vanno:\n" + "\n".join(problems))
    return slides


def slide_problems(slides: list[dict], post: dict) -> list[str]:
    """Le regole del modello «startup»: si apre col gancio e si chiude col sito, da 3 a 10 slide,
    i blocchi `once` al più una volta; poi quelle di ogni slide, dal suo blocco."""
    kinds = [slide.get("kind") for slide in slides]
    problems = []
    if kinds[:1] != ["gancio"] or kinds[-1:] != ["sito"]:
        problems.append("la prima slide è «gancio» e l'ultima «sito»")
    if not 3 <= len(slides) <= MAX_SLIDES:
        problems.append(f"{len(slides)} slide, ne servono da 3 a {MAX_SLIDES}")
    problems += [
        f"«{kind}» al più una volta"
        for kind in STARTUP.kinds
        if CATALOG[kind].once and kinds.count(kind) > 1
    ]
    research = by_source(post.get("research", []))
    photos = post.get("photos", [])
    for n, slide in enumerate(slides, start=1):
        kind = slide.get("kind")
        where = f"slide {n} ({kind})"
        if kind not in STARTUP.kinds:
            problems.append(f"{where}: tipo sconosciuto, sono {', '.join(STARTUP.kinds)}")
            continue
        problems += CATALOG[kind].problems_of(slide, Check(where, research, photos))
    return problems


def explainer_problems(slides: list[dict], facts: list[dict], max_seconds: int) -> list[str]:
    """Le regole del modello «spiegazione»: ogni slide un blocco tra i suoi (un punto, se non lo
    sceglie), con le regole del blocco (mai la stessa posa di fila), poi il reel intero entro
    `max_seconds`."""
    research = by_source(facts)
    problems = []
    for n, slide in enumerate(slides, start=1):
        where = f"slide {n} ({slide.get('title', '')})"
        kind = slide.get("kind", POINT)
        if kind not in SPIEGAZIONE.kinds:
            problems.append(
                f"{where}: tipo «{kind}» sconosciuto, sono {', '.join(SPIEGAZIONE.kinds)}"
            )
            continue
        previous = slides[n - 2] if n > 1 else None
        problems += CATALOG[kind].problems_of(slide, Check(where, research, previous=previous))
    if not problems and (seconds := reel_seconds(slides)) > max_seconds:
        problems.append(
            f"il reel dura {seconds} secondi, oltre i {max_seconds} di reel_seconds: "
            "accorcia i testi o togli una slide"
        )
    return problems


def slide_themes(slides: list[dict]) -> list[str]:
    """Il fondo di ogni slide: quello di copy.json, quello fisso del blocco o il primo dei suoi
    preferiti diverso dalla slide prima e da quella dopo."""
    themes: list[str] = []
    for n, slide in enumerate(slides):
        theme = slide.get("theme") or CATALOG[slide["kind"]].theme
        if theme is None:
            after = slides[n + 1] if n + 1 < len(slides) else {}
            taken = {
                themes[-1] if themes else None,
                after.get("theme") or (CATALOG[after["kind"]].theme if after else None),
            }
            theme = next(t for t in CATALOG[slide["kind"]].themes if t not in taken)
        themes.append(theme)
    return themes


def reel_seconds(slides: list[dict]) -> int:
    """Quanto dura il reel della spiegazione: la copertina (o l'immagine che la fa), una scena per
    slide e la chiusura."""
    return SPIEGAZIONE.reel_seconds({"slides": slides})


def cover_ms(first_scene: float) -> int:
    """Il momento della copertina del reel, in millisecondi, con la prima scena (il gancio di una
    startup, la copertina di una spiegazione) lunga `first_scene` secondi."""
    return round((first_scene - WIPE / 2 - COVER_MARGIN) * 1000)


def stale(text: str) -> list[str]:
    """Le frasi da evitare del brand pack (`texts.avoid`) che il testo contiene, senza badare alle
    maiuscole. Le cerca la didascalia (caption_problems) e il test dei testi fissi dei blocchi."""
    return [phrase for phrase in brand_texts.project().avoid if phrase in text.lower()]


def caption_problems(caption: str, facts: dict | None = None) -> list[str]:
    """Perché la didascalia non esce: vuota, troppo lunga o con troppi hashtag per Instagram, una
    frase da evitare, un'emoji se il brand pack non ne vuole, e le regole in più del brand pack sui
    fatti del post (`facts`, facts.json; nessuno per un testo senza post)."""
    if not caption.strip():
        return ["la didascalia è vuota"]
    texts = brand_texts.project()
    problems = [f"la didascalia dice «{phrase}», da evitare" for phrase in stale(caption)]
    if not texts.emoji and (found := EMOJI.findall(caption)):
        problems.append(f"la didascalia ha delle emoji ({' '.join(found)}), il brand pack no")
    if len(caption) > MAX_CAPTION_CHARS:
        problems.append(
            f"la didascalia ha {len(caption)} caratteri, più di {MAX_CAPTION_CHARS} (il limite "
            "di Instagram)"
        )
    if (tags := len(HASHTAG.findall(caption))) > MAX_HASHTAGS:
        problems.append(
            f"la didascalia ha {tags} hashtag, più di {MAX_HASHTAGS} (il limite di Instagram)"
        )
    return problems + texts.caption_problems(caption, facts or {})


__all__ = ["THEME_CLASSES"]
