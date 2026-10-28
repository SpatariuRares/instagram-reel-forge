"""Punto: una slide di una spiegazione. Un'etichetta, un titolo e la card con un contenuto solo (un
testo, una lista, una cifra della ricerca o un'illustrazione), con la presentatrice accanto nel
carosello e sotto nel reel, in una posa o un'espressione a mezzo busto. Nel reel resta il tempo di
leggerlo (README, «Spiegazioni»)."""

from pathlib import PurePath

from auxio_social.presenter import EXPRESSIONS, FIXED_POSES, POSES
from auxio_social.texts import MAX_WORDS, too_long, unknown_numbers

from .. import SLOT, Block, Check, Fill, slot_html, with_theme

# Un contenuto solo per slide: l'illustrazione è un file della cartella del post, generato e
# approvato (README, «Le illustrazioni»).
CONTENTS = ("text", "items", "value", "image")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
FIGURE_CHARS = 6
WORDS = {field: MAX_WORDS[field] for field in ("tag", "title", "label", "caption")}
# Nel reel una scena per punto, lunga quanto serve a leggerla: un secondo per l'entrata, poi 6
# parole al secondo, da 4 a 9 secondi.
SCENE_LEAD = 1
WORDS_PER_SECOND = 6
SCENE_SECONDS = (4, 9)
# La presentatrice a destra della card o, con `side` «sinistra», a sinistra (il modello
# «spiegazione» le alterna).
LEFT = "sinistra"


def reading_seconds(slide: dict) -> int:
    """Il tempo di leggere un punto, in secondi interi."""
    fields = ("text", "value", "label", "caption")
    said = [slide["title"], *(str(slide.get(field, "")) for field in fields)]
    words = len(" ".join([*said, *(row for _, row in slide.get("items", []))]).split())
    return round(SCENE_LEAD + words / WORDS_PER_SECOND)


def scene_seconds(slide: dict) -> int:
    """Quanto resta in scena un punto nel reel: il tempo di leggerlo, da 4 a 9 secondi."""
    low, high = SCENE_SECONDS
    return min(max(reading_seconds(slide), low), high)


def point_problems(slide: dict, check: Check) -> list[str]:
    """Le regole di un punto: etichetta, titolo e posa, poi un contenuto solo (`text`, `items`, la
    cifra `value` con `label` e `source`, o l'illustrazione `image` con la `caption`
    facoltativa); il tetto di parole, le cifre solo dai fatti della ricerca, il tempo di leggerlo
    nel reel e una posa che c'è, non quelle di copertina e chiusura né quella del punto prima."""
    where = check.where
    missing = [name for name in ("tag", "title", "pose") if not slide.get(name)]
    contents = [name for name in CONTENTS if name in slide]
    if len(contents) != 1:
        missing.append("un contenuto solo tra text, items, value e image")
    elif contents == ["value"]:
        missing += [name for name in ("label", "source") if not slide.get(name)]
    if missing:
        return [f"{where}: manca {', '.join(missing)}"]
    problems = too_long(slide, where, WORDS)
    if "image" in slide:
        image = str(slide["image"])
        # Solo un nome: la resa copia il file dalla cartella del post, mai da altrove.
        if PurePath(image).name != image or image.startswith("."):
            problems.append(f"{where}: «image» è il nome di un file nella cartella del post")
        elif PurePath(image).suffix.lower() not in IMAGE_SUFFIXES:
            problems.append(f"{where}: «image» è un PNG, un JPEG o un WebP")
    if "value" in slide and len(slide["value"]) > FIGURE_CHARS:
        problems.append(f"{where}: «value» oltre {FIGURE_CHARS} caratteri")
    if "source" in slide and slide["source"] not in check.research:
        return [*problems, f"{where}: la fonte non è tra i fatti di research in facts.json"]
    unknown = unknown_numbers(slide, check.research)
    if unknown:
        problems.append(f"{where}: {', '.join(unknown)} non è nei fatti della ricerca")
    if reading_seconds(slide) > SCENE_SECONDS[1]:
        problems.append(f"{where}: nel reel non si legge in {SCENE_SECONDS[1]} secondi")
    if slide["pose"] in FIXED_POSES:
        problems.append(f"{where}: «{slide['pose']}» è di copertina e chiusura")
    elif slide["pose"] not in POSES + EXPRESSIONS:
        problems.append(f"{where}: «{slide['pose']}» non è una posa né un'espressione")
    if check.previous and slide["pose"] == check.previous.get("pose"):
        problems.append(f"{where}: la stessa posa della slide prima")
    return problems


def fill(source: str, slide: dict, fill: Fill) -> str:
    """Il punto nel frammento: i testi, il fondo, la posa e il lato della presentatrice; un'
    espressione a mezzo busto sta sotto la card nel carosello e appoggiata al fondo nel reel."""
    source = SLOT.sub(lambda slot: slot_html(slot[1], slide, slot[2]), source)
    source = with_theme(source, slide).replace(
        "presenter/spiega.png", f"presenter/{slide['pose']}.png"
    )
    left, bust = slide.get("side") == LEFT, slide["pose"] in EXPRESSIONS
    if fill.format == "carousel":
        stage = f"stage{' stage--left' if left else ''}{' stage--bust' if bust else ''}"
        return source.replace('class="stage"', f'class="{stage}"')
    presenter = f"presenter{' presenter--left' if left else ''}{' presenter--bust' if bust else ''}"
    return source.replace('class="presenter"', f'class="{presenter}"')


BLOCK = Block(
    name="punto",
    check=point_problems,
    fill=fill,
    seconds=lambda slide, post: scene_seconds(slide),
)
