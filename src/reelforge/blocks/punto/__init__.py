"""Punto: una slide di una spiegazione. Un'etichetta, un titolo e la card con un contenuto solo (un
testo, una lista, una cifra della ricerca o un'illustrazione), con la presentatrice accanto nel
carosello e sotto nel reel, in una posa o un'espressione a mezzo busto. Nel reel resta il tempo di
leggerlo (README, «Spiegazioni»).

Le opzioni della presentatrice: la posa (`pose`), il lato (`side`; se manca lo sceglie il modello)
e se c'è (`presenter`, sì se manca). Una slide la mostra una volta sola: un'illustrazione che l'ha
già dentro (`image_has_presenter`) vuole `"presenter": false`."""

import re

from auxio_social import brand
from auxio_social.presenter import IMAGE, fixed_poses
from auxio_social.texts import MAX_WORDS, too_long, unknown_numbers

from .. import IMAGE_HAS_PRESENTER, SLOT, Block, Check, Fill, image_problems, slot_html, with_theme

# Un contenuto solo per slide: l'illustrazione è un file della cartella del post, generato e
# approvato (README, «Le illustrazioni»).
CONTENTS = ("text", "items", "value", "image")
FIGURE_CHARS = 6
WORDS = {field: MAX_WORDS[field] for field in ("tag", "title", "label", "caption")}
# Nel reel una scena per punto, lunga quanto serve a leggerla: un secondo per l'entrata, poi 6
# parole al secondo, da 4 a 9 secondi.
SCENE_LEAD = 1
WORDS_PER_SECOND = 6
SCENE_SECONDS = (4, 9)
# La presentatrice a destra della card o, con `side` «sinistra», a sinistra (il modello
# «spiegazione» le alterna, se la slide non sceglie).
LEFT = "sinistra"
SIDES = ("destra", LEFT)
# La presentatrice nei frammenti, che una slide senza (`"presenter": false`) toglie.
PRESENTER = {
    "carousel": re.compile(r'\n\s*<img [^>]*class="presenter"[^>]*>'),
    "reel": re.compile(r'\n\s*<div [^>]*class="presenter"[^>]*><img [^>]*></div>'),
}


def has_presenter(slide: dict) -> bool:
    """Se la slide mostra la presentatrice ritagliata: sì, se il brand pack ne ha una e la slide
    non dice `"presenter": false`."""
    return brand.current().presenter is not None and slide.get("presenter", True) is not False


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
    """Le regole di un punto: etichetta, titolo e posa (se c'è la presentatrice), poi un contenuto
    solo (`text`, `items`, la cifra `value` con `label` e `source`, o l'illustrazione `image` con
    la `caption` facoltativa); il tetto di parole, le cifre solo dai fatti della ricerca, il tempo
    di leggerlo nel reel, le opzioni della presentatrice, mostrata una volta sola, e una posa che
    c'è, non quelle di copertina e chiusura né quella del punto prima."""
    where = check.where
    shown = has_presenter(slide)
    required = ("tag", "title", "pose") if shown else ("tag", "title")
    missing = [name for name in required if not slide.get(name)]
    contents = [name for name in CONTENTS if name in slide]
    if len(contents) != 1:
        missing.append("un contenuto solo tra text, items, value e image")
    elif contents == ["value"]:
        missing += [name for name in ("label", "source") if not slide.get(name)]
    if missing:
        return [f"{where}: manca {', '.join(missing)}"]
    problems = too_long(slide, where, WORDS) + presenter_problems(slide, where)
    if "image" in slide:
        problems += image_problems(slide, where)
    if "value" in slide and len(slide["value"]) > FIGURE_CHARS:
        problems.append(f"{where}: «value» oltre {FIGURE_CHARS} caratteri")
    if "source" in slide and slide["source"] not in check.research:
        return [*problems, f"{where}: la fonte non è tra i fatti di research in facts.json"]
    unknown = unknown_numbers(slide, check.research)
    if unknown:
        problems.append(f"{where}: {', '.join(unknown)} non è nei fatti della ricerca")
    if reading_seconds(slide) > SCENE_SECONDS[1]:
        problems.append(f"{where}: nel reel non si legge in {SCENE_SECONDS[1]} secondi")
    presenter = brand.current().presenter
    if presenter is None and "pose" in slide:
        problems.append(f"{where}: il brand pack non ha la presentatrice, togli «pose»")
    if not shown:
        return problems
    if slide["pose"] in fixed_poses(presenter):
        problems.append(f"{where}: «{slide['pose']}» è di copertina e chiusura")
    elif slide["pose"] not in presenter.poses + presenter.expressions:
        problems.append(f"{where}: «{slide['pose']}» non è una posa né un'espressione")
    if check.previous and slide["pose"] == check.previous.get("pose"):
        problems.append(f"{where}: la stessa posa della slide prima")
    return problems


def presenter_problems(slide: dict, where: str) -> list[str]:
    """Le opzioni della presentatrice: `presenter` sì o no, `side` tra i due lati, e mai due volte
    nella slide, ritagliata accanto alla card e dentro l'illustrazione."""
    problems = []
    if slide.get("presenter", True) not in (True, False):
        problems.append(f"{where}: «presenter» è true o false")
    if "side" in slide and slide["side"] not in SIDES:
        problems.append(f"{where}: «side» è {' o '.join(SIDES)}")
    if slide.get(IMAGE_HAS_PRESENTER) and "image" not in slide:
        problems.append(f"{where}: «{IMAGE_HAS_PRESENTER}» vale solo con «image»")
    elif slide.get(IMAGE_HAS_PRESENTER) and has_presenter(slide):
        problems.append(
            f"{where}: la presentatrice è già nell'immagine e una slide la mostra una volta sola: "
            'scrivi "presenter": false'
        )
    return problems


def fill(source: str, slide: dict, fill: Fill) -> str:
    """Il punto nel frammento: i testi, il fondo, la posa e il lato della presentatrice; un'
    espressione a mezzo busto sta sotto la card nel carosello e appoggiata al fondo nel reel. Senza
    la presentatrice la card prende tutta la larghezza."""
    source = SLOT.sub(lambda slot: slot_html(slot[1], slide, slot[2]), source)
    source = with_theme(source, slide)
    if not has_presenter(slide):
        return PRESENTER[fill.format].sub("", source, count=1)
    source = IMAGE.sub(f"assets/presenter/{slide['pose']}.png", source, count=1)
    left, bust = slide.get("side") == LEFT, slide["pose"] in brand.current().presenter.expressions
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
