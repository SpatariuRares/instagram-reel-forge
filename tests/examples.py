"""Una startup e una spiegazione inventate, per i test, e gli esempi del bucket privato."""

import json
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from auxio_social import schedule

# Il confine tra Business Suite e coda nei test: le date dei casi (19/11 in Business Suite, 20/11
# in coda) sono scritte su questo, non sul LAST_BUSINESS_SUITE_DAY di produzione, che cambia.
LAST_BUSINESS_SUITE_DAY = date(2026, 11, 19)


def pin_business_suite() -> None:
    """Da chiamare in setUpModule: fissa il confine dei test finché il modulo gira."""
    patcher = mock.patch.object(schedule, "LAST_BUSINESS_SUITE_DAY", LAST_BUSINESS_SUITE_DAY)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


# Gli esempi canonici dei file del bucket privato (ADR-0013), letti anche dai test del Worker in
# frontend/publisher/__tests__/contract.spec.ts: un formato che cambia cambia qui, per tutti e due.
CONTRACT = Path(__file__).parents[1] / "contract"


def contract(name: str) -> Any:
    """L'esempio `name` di social/contract/, già letto dal JSON."""
    return json.loads((CONTRACT / name).read_text())


FACTS = [{"url": "https://www.registro.example/dati", "fact": "Le startup sono 1.200 nel 2026"}]
FIGURE = {
    "tag": "In numeri",
    "title": "Quante sono",
    "value": "1.200",
    "label": "startup in Italia",
    "source": "https://www.registro.example/dati",
    "pose": "presenta",
}


def startup(*slides: dict, photos: tuple[str, ...] = ()) -> dict:
    """Un post composto per una startup inventata, con un fatto della ricerca."""
    post = {
        "name": "Officine Lumen",
        "research": [
            {"url": "https://lumen.example/", "fact": "Lampade con 3 sensori, in 12 paesi"}
        ],
        "photos": list(photos),
    }
    return post | ({"slides": list(slides)} if slides else {})


def write_post(folder: Path, cf: str, state: str = "") -> None:
    """I testi di un post in content/<stato>/<cf>/, come li scrivono `build.py facts` e la skill;
    senza stato direttamente in `folder`, come una prova di examples/."""
    target = folder / state / cf
    target.mkdir(parents=True)
    facts = {
        "cf": cf,
        "name": "Officine Lumen",
        "places": ["Modena"],
        "region": "EMILIA-ROMAGNA",
        "site": "https://www.lumen.example/",
        "points": [[10.9252, 44.6471]],
        "research": [],
    }
    copy = {
        "hook": "Lampade che si accendono da sole? Modena. 💡",
        "emoji": "💡",
        "what": "Officine Lumen fa lampade che si accendono quando entri.",
    }
    (target / "facts.json").write_text(json.dumps(facts, ensure_ascii=False))
    (target / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
