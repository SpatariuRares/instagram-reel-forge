"""I testi e i fatti di un post: facts.json dalla fonte del suo tipo (facts.py), copy.json scritto
con la skill, e il post composto dai due dal suo modello (models.py), con la didascalia."""

import json
import sys
from pathlib import Path

from .models import EXPLAINER, all_models, model_of
from .paths import CONTENT, post_folder
from .rules import caption_problems, explainer_problems
from .texts import hook_text

# Una spiegazione («Cos'è una startup innovativa», `"format": "explainer"`) non parla di una
# startup: facts.json ha solo la ricerca (`research`), il modello è «spiegazione» (models.py), e
# copy.json ha il resto, con le fonti nella didascalia.
EXPLAINER_FIELDS = ("name", "hook", "emoji", "slides", "caption", "reel_seconds")
# I tipi di contenuto che una voce del calendario può avere: il reel e il post (un'immagine o, per i
# contenuti di prima, un carosello).
KINDS = ("post", "reel")
# I tipi di una voce che non li scrive (`kinds` in calendar.json): solo il reel. Il carosello
# gemello del reel non si fa più (decisione del 2026-11-14): un post esce solo se la voce lo chiede.
DEFAULT_KINDS = ("reel",)


def first_scene(copy: dict | None) -> float:
    """Quanto dura la prima scena del reel, in secondi, da copy.json (anche non composto): lo dice
    il blocco della prima scena del suo modello (Model.first_scene), lo stesso della resa. La usa
    la copertina della coda. Senza copy.json (None: un giorno che il calendario non ha) la più
    corta tra i modelli, che va bene per ogni reel."""
    if copy is None:
        return min(model.first_scene({}) for model in all_models())
    return model_of(copy).first_scene(copy)


def composed(cf: str, folder: Path = CONTENT, copy: dict | None = None) -> dict:
    """copy.json completato dal suo modello coi fatti, tutti e due nella cartella del post
    (`post_folder`): le variabili dei modelli e la didascalia. Con `copy`, quello al posto di
    copy.json: lo studio controlla una didascalia prima di scriverla."""
    saved = post_folder(cf, folder)
    if copy is None:
        copy = json.loads((saved / "copy.json").read_text())
    return model_of(copy).compose(cf, saved, copy)


def explainer(cf: str, saved: Path, copy: dict) -> dict:
    """Una spiegazione, dalla sua cartella `saved`: ha già tutto in copy.json; i fatti sono solo
    la ricerca, se c'è."""
    missing = [field for field in EXPLAINER_FIELDS if not copy.get(field)]
    if missing:
        sys.exit(f"copy.json di {cf} senza {', '.join(missing)}")
    known = saved / "facts.json"
    found = json.loads(known.read_text()) if known.exists() else {}
    research = found.get("research", [])
    problems = explainer_problems(copy["slides"], research, copy["reel_seconds"])
    problems += caption_problems(copy["caption"], found)
    # Le illustrazioni approvate stanno accanto a copy.json, dove le copia la resa.
    images = [saved / str(slide["image"]) for slide in copy["slides"] if "image" in slide]
    problems += [f"{image.name} non è in {saved}" for image in images if not image.is_file()]
    if problems:
        sys.exit(f"le slide di {copy['name']} non vanno:\n" + "\n".join(problems))
    return copy | {"research": research, "hook_text": hook_text(copy["hook"]), "images": images}


__all__ = ["EXPLAINER"]
