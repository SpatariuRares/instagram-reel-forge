"""Immagine: un'immagine a tutta larghezza (un meme, un'illustrazione), senza card né presentatrice
ritagliata, col titolo su una riga sopra. Le scritte, se ci sono, sono già nell'immagine: il blocco
mostra solo quella. Come prima slide di una spiegazione è la copertina, al posto di `copertina`:
l'etichetta del post (`tag_hook`) piccola, col marchio, e nel carosello «Scorri →» in fondo
(README, «Le immagini a tutta pagina»). Nel reel resta 4 secondi, il tempo di guardarla."""

import html
import re

from auxio_social.texts import too_long, unknown_numbers

from .. import (
    ILLUSTRATIONS,
    IMAGE_HAS_PRESENTER,
    SLOT,
    Block,
    Check,
    Fill,
    image_problems,
    slot_html,
    with_theme,
)

# Il titolo sta su una riga, nel carosello e nel reel: al più 5 parole e 20 caratteri.
WORDS = {"tag": 3, "title": 5}
TITLE_CHARS = 20
# Solo l'immagine, il titolo e l'etichetta: niente testo, lista, cifra, didascalia né posa.
FIELDS = ("kind", "image", "title", "tag", IMAGE_HAS_PRESENTER)
SECONDS = 4
# L'etichetta della copertina se il post non ne sceglie una (`tag_hook`), come in `copertina`.
COVER_TAG = "Da sapere"
# L'immagine d'esempio dei frammenti, e «Scorri», che c'è solo nella copertina.
SAMPLE = f"{ILLUSTRATIONS}/meme.png"
COVER_ONLY = re.compile(r"[ \t]*<!-- cover -->.*?<!-- /cover -->\n?", re.DOTALL)


def image_slide_problems(slide: dict, check: Check) -> list[str]:
    """Le regole di un'immagine: il file (`image`) e il titolo, su una riga, l'etichetta
    facoltativa, le cifre del titolo solo dai fatti della ricerca, e nessun altro campo: le scritte
    stanno nell'immagine e la presentatrice, se c'è, anche."""
    where = check.where
    missing = [name for name in ("image", "title") if not slide.get(name)]
    if missing:
        return [f"{where}: manca {', '.join(missing)}"]
    problems = too_long(slide, where, WORDS) + image_problems(slide, where)
    if len(slide["title"]) > TITLE_CHARS:
        problems.append(f"{where}: «title» oltre {TITLE_CHARS} caratteri, non sta su una riga")
    extra = [name for name in slide if name not in FIELDS]
    if extra:
        problems.append(
            f"{where}: «immagine» mostra solo l'immagine e il titolo, senza {', '.join(extra)}"
        )
    unknown = unknown_numbers(slide, check.research)
    if unknown:
        problems.append(f"{where}: {', '.join(unknown)} non è nei fatti della ricerca")
    return problems


def fill(source: str, slide: dict, fill: Fill) -> str:
    """L'immagine nel frammento, col titolo e il fondo. L'etichetta è quella della slide o, nella
    copertina, quella del post; senza, non c'è. «Scorri» solo nella copertina."""
    cover = slide.get("cover", False)
    tag = slide.get("tag") or (fill.post.get("tag_hook", COVER_TAG) if cover else "")
    shown = dict(slide, tag=tag)
    source = SLOT.sub(lambda slot: slot_html(slot[1], shown, slot[2]), source)
    source = with_theme(source, slide).replace(
        SAMPLE, f"{ILLUSTRATIONS}/{html.escape(slide['image'])}"
    )
    if cover:
        return source.replace("<!-- cover -->", "").replace("<!-- /cover -->", "")
    return COVER_ONLY.sub("", source)


BLOCK = Block(
    name="immagine",
    opens=True,
    check=image_slide_problems,
    fill=fill,
    seconds=lambda slide, post: SECONDS,
)
