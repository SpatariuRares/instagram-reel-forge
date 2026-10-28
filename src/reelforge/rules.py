"""Il catalogo delle slide e le regole che build.py controlla prima di comporre (README, «Le slide
del post» e «Spiegazioni»): ognuna si ferma con l'elenco di quelle che non tornano."""

import itertools
import re
import sys
from pathlib import PurePath

from .presenter import EXPRESSIONS, FIXED_POSES, POSES

# Le slide del post: un blocco del modello per tipo, nell'ordine di `slides` in copy.json; senza,
# la sequenza di sempre. Si apre col gancio e si chiude col sito.
DEFAULT_SLIDES = ({"kind": "gancio"}, {"kind": "chi"}, {"kind": "dove"}, {"kind": "sito"})
SINGLE_KINDS = ("gancio", "chi", "dove", "sito")
# I campi obbligatori delle slide a scelta, e il tetto di parole di ogni testo.
KIND_FIELDS = {
    "numero": ("value", "label", "source"),
    "fatto": ("text", "source"),
    "domanda": ("question",),
    "lista": ("title", "items"),
    "foto": ("photo",),
}
MAX_WORDS = {"tag": 3, "label": 8, "text": 25, "question": 14, "title": 6, "caption": 12}
ROW_WORDS = 8
LIST_ROWS = (3, 5)
FIGURE_CHARS = 6
MAX_SLIDES = 10  # il limite di Instagram per un carosello
# I contenuti di una slide della spiegazione, uno solo per slide: l'illustrazione è un file della
# cartella del post, generato e approvato (README, «Le illustrazioni»).
EXPLAINER_CONTENTS = ("text", "items", "value", "image")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# I fondi, mai lo stesso in due slide vicine: fisso dove i colori sono pensati per quel fondo (la
# sagoma sul lime, la mappa e la foto sul nero), in ordine di preferenza per le altre.
THEME_CLASSES = {
    "lime": "slide--lime",
    "chiaro": "slide--light",
    "nero": "slide--ink",
    "tenue": "slide--soft",
}
FIXED_THEMES = {"gancio": "lime", "chi": "chiaro", "dove": "nero", "sito": "tenue", "foto": "nero"}
PREFERRED_THEMES = {
    "numero": ("nero", "lime", "tenue", "chiaro"),
    "fatto": ("tenue", "chiaro", "lime", "nero"),
    "domanda": ("nero", "lime", "tenue", "chiaro"),
    "lista": ("chiaro", "tenue", "lime", "nero"),
}
# Nel reel della spiegazione una scena per slide, lunga quanto serve a leggerla: un secondo per
# l'entrata, poi 6 parole al secondo, da 4 a 9 secondi; prima la copertina e dopo la chiusura,
# fisse. Il totale non supera `reel_seconds` di copy.json, la durata chiesta all'utente.
SCENE_LEAD = 1
WORDS_PER_SECOND = 6
SCENE_SECONDS = (4, 9)
REEL_COVER = 3
REEL_END = 3
# Nel reel di una startup il gancio e «Chi è» restano quanto serve a leggerli: 3,5 parole al
# secondo, come la critica dei reel (.claude/skills/auxio-critica), mezzo secondo per l'entrata e
# mezzo per l'ultimo colpo (la risposta, il timbro della card). Il gancio da 3 a 4 secondi, nome e
# cosa fa da 5 a 7,5; dove e chiusura hanno i tempi fissi del modello.
HOOK_WORDS_PER_SECOND = 3.5
HOOK_SECONDS = (3, 4)
WHO_SECONDS = (5, 7.5)
# La tendina tra due scene del reel: attraversa lo schermo in WIPE secondi ed è tutta sopra a
# metà, sul taglio, quindi entra mezzo WIPE prima della fine della scena.
WIPE = 0.5
# La copertina del reel (`cover` del manifesto, il `thumb_offset` di Meta): l'ultimo istante della
# prima scena prima della tendina, con un fotogramma e mezzo di margine. Lì il gancio è tutto sullo
# schermo, come nella copertina del post: la domanda dal primo fotogramma, la risposta e la città
# entro 2 secondi, l'adesivo da 2,2. Prima la risposta può mancare, dopo la tendina lo copre.
COVER_MARGIN = 0.05


def slides_of(post: dict) -> list[dict]:
    """Le slide del post da copy.json (o la sequenza di sempre), ognuna col suo fondo. Si ferma
    con l'elenco delle regole del README che non rispetta."""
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
    """Le regole delle slide: l'ordine, i campi, il tetto di parole, i fondi, e i numeri solo dai
    fatti della ricerca, quello della loro fonte per «numero» e «fatto»."""
    kinds = [slide.get("kind") for slide in slides]
    problems = []
    if kinds[:1] != ["gancio"] or kinds[-1:] != ["sito"]:
        problems.append("la prima slide è «gancio» e l'ultima «sito»")
    if not 3 <= len(slides) <= MAX_SLIDES:
        problems.append(f"{len(slides)} slide, ne servono da 3 a {MAX_SLIDES}")
    problems += [f"«{kind}» al più una volta" for kind in SINGLE_KINDS if kinds.count(kind) > 1]
    research = by_source(post.get("research", []))
    photos = post.get("photos", [])
    for n, slide in enumerate(slides, start=1):
        kind = slide.get("kind")
        where = f"slide {n} ({kind})"
        if kind not in SINGLE_KINDS and kind not in KIND_FIELDS:
            known_kinds = ", ".join([*SINGLE_KINDS, *KIND_FIELDS])
            problems.append(f"{where}: tipo sconosciuto, sono {known_kinds}")
            continue
        missing = [field for field in KIND_FIELDS.get(kind, ()) if not slide.get(field)]
        if missing:
            problems.append(f"{where}: manca {', '.join(missing)}")
            continue
        problems += [
            f"{where}: «{field}» oltre {limit} parole"
            for field, limit in MAX_WORDS.items()
            if len(str(slide.get(field, "")).split()) > limit
        ]
        theme = slide.get("theme")
        if theme is not None and theme not in THEME_CLASSES:
            problems.append(
                f"{where}: fondo «{theme}» sconosciuto, sono {', '.join(THEME_CLASSES)}"
            )
        if kind in FIXED_THEMES and theme not in (None, FIXED_THEMES[kind]):
            problems.append(f"{where}: il fondo è sempre «{FIXED_THEMES[kind]}»")
        if "source" in slide and slide["source"] not in research:
            problems.append(f"{where}: la fonte non è tra i fatti di research in facts.json")
            continue
        unknown = unknown_numbers(slide, research)
        if unknown:
            problems.append(f"{where}: {', '.join(unknown)} non è nei fatti della ricerca")
        if kind == "numero" and len(slide["value"]) > FIGURE_CHARS:
            problems.append(f"{where}: «value» oltre {FIGURE_CHARS} caratteri")
        if kind == "lista":
            rows = slide["items"]
            if not LIST_ROWS[0] <= len(rows) <= LIST_ROWS[1]:
                problems.append(f"{where}: {len(rows)} righe, ne servono da 3 a 5")
            if any(len(row.split()) > ROW_WORDS for _, row in rows):
                problems.append(f"{where}: una riga oltre {ROW_WORDS} parole")
        if kind == "foto" and slide["photo"] not in range(1, len(photos) + 1):
            problems.append(
                f"{where}: «photo» è il numero di una delle {len(photos)} foto dei Dati comunicati"
                if photos
                else f"{where}: la startup non ha foto nei Dati comunicati"
            )
    return problems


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
    fields = ("tag", "value", "label", "text", "question", "title", "caption")
    said = " ".join(
        [str(slide.get(field, "")) for field in fields] + [row for _, row in slide.get("items", [])]
    )
    return [number for number in NUMBER.findall(said) if number not in known]


def explainer_problems(slides: list[dict], facts: list[dict], max_seconds: int) -> list[str]:
    """Le regole delle slide di una spiegazione: etichetta, titolo e posa, poi un contenuto solo
    (`text`, `items`, la cifra `value` con `label` e `source`, o l'illustrazione `image` con la
    `caption` facoltativa); il tetto di parole, le cifre solo dai fatti della ricerca, il tempo di
    leggerla nel reel e mai la stessa posa di fila. Poi il reel intero entro `max_seconds`."""
    research = by_source(facts)
    problems = []
    for n, slide in enumerate(slides, start=1):
        where = f"slide {n} ({slide.get('title', '')})"
        missing = [field for field in ("tag", "title", "pose") if not slide.get(field)]
        contents = [field for field in EXPLAINER_CONTENTS if field in slide]
        if len(contents) != 1:
            missing.append("un contenuto solo tra text, items, value e image")
        elif contents == ["value"]:
            missing += [field for field in ("label", "source") if not slide.get(field)]
        if missing:
            problems.append(f"{where}: manca {', '.join(missing)}")
            continue
        problems += [
            f"{where}: «{field}» oltre {MAX_WORDS[field]} parole"
            for field in ("tag", "title", "label", "caption")
            if len(str(slide.get(field, "")).split()) > MAX_WORDS[field]
        ]
        if "image" in slide:
            image = str(slide["image"])
            # Solo un nome: la resa copia il file dalla cartella del post, mai da altrove.
            if PurePath(image).name != image or image.startswith("."):
                problems.append(f"{where}: «image» è il nome di un file nella cartella del post")
            elif PurePath(image).suffix.lower() not in IMAGE_SUFFIXES:
                problems.append(f"{where}: «image» è un PNG, un JPEG o un WebP")
        if "value" in slide and len(slide["value"]) > FIGURE_CHARS:
            problems.append(f"{where}: «value» oltre {FIGURE_CHARS} caratteri")
        if "source" in slide and slide["source"] not in research:
            problems.append(f"{where}: la fonte non è tra i fatti di research in facts.json")
            continue
        unknown = unknown_numbers(slide, research)
        if unknown:
            problems.append(f"{where}: {', '.join(unknown)} non è nei fatti della ricerca")
        if reading_seconds(slide) > SCENE_SECONDS[1]:
            problems.append(f"{where}: nel reel non si legge in {SCENE_SECONDS[1]} secondi")
        if slide["pose"] in FIXED_POSES:
            problems.append(f"{where}: «{slide['pose']}» è di copertina e chiusura")
        elif slide["pose"] not in POSES + EXPRESSIONS:
            problems.append(f"{where}: «{slide['pose']}» non è una posa né un'espressione")
        if n > 1 and slide["pose"] == slides[n - 2].get("pose"):
            problems.append(f"{where}: la stessa posa della slide prima")
    if not problems and (seconds := reel_seconds(slides)) > max_seconds:
        problems.append(
            f"il reel dura {seconds} secondi, oltre i {max_seconds} di reel_seconds: "
            "accorcia i testi o togli una slide"
        )
    return problems


def slide_themes(slides: list[dict]) -> list[str]:
    """Il fondo di ogni slide: quello di copy.json, quello fisso del tipo o il primo dei preferiti
    diverso dalla slide prima e da quella dopo."""
    themes: list[str] = []
    for n, slide in enumerate(slides):
        theme = slide.get("theme") or FIXED_THEMES.get(slide["kind"])
        if theme is None:
            after = slides[n + 1] if n + 1 < len(slides) else {}
            taken = {
                themes[-1] if themes else None,
                after.get("theme") or FIXED_THEMES.get(after.get("kind")),
            }
            theme = next(t for t in PREFERRED_THEMES[slide["kind"]] if t not in taken)
        themes.append(theme)
    return themes


def reading_seconds(slide: dict) -> int:
    """Il tempo di leggere una slide della spiegazione, in secondi interi."""
    fields = ("text", "value", "label", "caption")
    said = [slide["title"], *(str(slide.get(field, "")) for field in fields)]
    words = len(" ".join([*said, *(row for _, row in slide.get("items", []))]).split())
    return round(SCENE_LEAD + words / WORDS_PER_SECOND)


def scene_seconds(slide: dict) -> int:
    """Quanto resta in scena una slide del reel: il tempo di leggerla, da 4 a 9 secondi."""
    low, high = SCENE_SECONDS
    return min(max(reading_seconds(slide), low), high)


def reading_scene(text: str, bounds: tuple[float, float]) -> float:
    """Quanto resta in scena un testo del reel di una startup, al decimo di secondo."""
    low, high = bounds
    return min(max(round(len(text.split()) / HOOK_WORDS_PER_SECOND + 1, 1), low), high)


def hook_seconds(hook: str) -> float:
    return reading_scene(hook, HOOK_SECONDS)


def who_seconds(who: str) -> float:
    """La scena «Chi è»: il nome e cosa fa."""
    return reading_scene(who, WHO_SECONDS)


def reel_seconds(slides: list[dict]) -> int:
    """Quanto dura il reel della spiegazione: copertina, una scena per slide e chiusura."""
    return REEL_COVER + sum(scene_seconds(slide) for slide in slides) + REEL_END


def cover_ms(first_scene: float) -> int:
    """Il momento della copertina del reel, in millisecondi, con la prima scena (il gancio di una
    startup, la copertina di una spiegazione) lunga `first_scene` secondi."""
    return round((first_scene - WIPE / 2 - COVER_MARGIN) * 1000)
