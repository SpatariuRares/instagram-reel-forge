"""A made-up company and explainer, for the engine tests."""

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
    """A composed post for a made-up company, with one research fact."""
    post = {
        "name": "Officine Lumen",
        "research": [
            {"url": "https://lumen.example/", "fact": "Lampade con 3 sensori, in 12 paesi"}
        ],
        "photos": list(photos),
    }
    return post | ({"slides": list(slides)} if slides else {})


def write_post(folder: Path, cf: str, state: str = "") -> None:
    """The texts of a profile post (the default model of the test brand pack) in
    content/<state>/<cf>/, as `reelforge facts` and the skills write them; without a state directly
    in `folder`, like an example of examples/."""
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
