"""Un'azienda e una spiegazione inventate, per i test del motore."""

import json
from pathlib import Path

FACTS = [{"url": "https://www.dati.example/stock-option", "fact": "Le aziende sono 1.200 nel 2026"}]
FIGURE = {
    "tag": "In numeri",
    "title": "Quante sono",
    "value": "1.200",
    "label": "aziende con un piano",
    "source": "https://www.dati.example/stock-option",
    "pose": "presenta",
}


def company(*slides: dict, photos: tuple[str, ...] = ()) -> dict:
    """Un post composto per un'azienda inventata, con un fatto della ricerca."""
    post = {
        "name": "Officine Lumen",
        "research": [
            {"url": "https://lumen.example/", "fact": "Lampade con 3 sensori, in 12 paesi"}
        ],
        "photos": list(photos),
    }
    return post | ({"slides": list(slides)} if slides else {})


def write_post(folder: Path, cf: str, state: str = "") -> None:
    """I testi di una scheda (il modello di default del brand pack di prova) in
    content/<stato>/<cf>/, come li scrivono `reelforge facts` e le skill; senza stato direttamente
    in `folder`, come una prova di examples/."""
    target = folder / state / cf
    target.mkdir(parents=True)
    facts = {
        "name": "Officine Lumen",
        "site": "https://www.lumen.example/",
        "research": [{"url": "https://www.lumen.example/", "fact": "Lampade con 3 sensori"}],
    }
    copy = {
        "hook": "Lampade che si accendono da sole? Ecco come. 💡",
        "emoji": "💡",
        "what": "Officine Lumen fa lampade che si accendono quando entri.",
        "slides": [{"kind": "chi"}],
    }
    (target / "facts.json").write_text(json.dumps(facts, ensure_ascii=False))
    (target / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
