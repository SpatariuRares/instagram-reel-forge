"""«scheda», il modello del brand pack di prova: la scheda di un'azienda con i blocchi del motore
che la spiegazione non usa (chi, numero, fatto, foto, domanda, lista), così l'esempio del modello
li mostra tutti nell'anteprima e nel riferimento. Il carosello ha la copertina e le slide di
copy.json, coi loro fondi; il reel la copertina e chi. Lo stesso contratto di un modello vero di
un brand pack: un file con MODEL, che importa solo l'API pubblica del motore."""

import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

from reelforge.api import (
    CATALOG,
    Check,
    Model,
    brand_texts,
    by_source,
    caption_problems,
    hook_text,
    slide_themes,
)

# I testi che copy.json di una scheda ha sempre.
FIELDS = ("hook", "emoji", "what", "slides")
# I blocchi che le slide di copy.json possono scegliere.
KINDS = ("chi", "numero", "fatto", "foto", "domanda", "lista")


def compose(cf: str, folder: Path, copy: dict) -> dict:
    """La scheda dalla sua cartella: copy.json coi fatti (nome, ricerca, foto), le slide coi loro
    fondi e la didascalia. Si ferma con le regole che non tornano."""
    missing = [field for field in FIELDS if not copy.get(field)]
    if missing:
        sys.exit(f"copy.json di {cf} senza {', '.join(missing)}")
    known = json.loads((folder / "facts.json").read_text())
    post = {
        "name": known["name"],
        "research": known.get("research", []),
        "photos": known.get("photos", []),
        "what_key": "",
        **copy,
    }
    slides = [dict(slide) for slide in post["slides"]]
    research = by_source(post["research"])
    problems = []
    for n, slide in enumerate(slides, start=1):
        where = f"slide {n} ({slide.get('kind')})"
        if slide.get("kind") not in KINDS:
            problems.append(f"{where}: tipo sconosciuto, sono {', '.join(KINDS)}")
            continue
        problems += CATALOG[slide["kind"]].problems_of(
            slide, Check(where, research, post["photos"])
        )
    if problems:
        sys.exit(f"le slide di {cf} non vanno:\n" + "\n".join(problems))
    for slide, theme in zip(slides, slide_themes(slides), strict=True):
        slide["theme"] = theme
    post["slides"] = slides
    post["hook_text"] = hook_text(post["hook"])
    if "caption" not in post:
        post["caption"] = caption(post, known)
    if found := caption_problems(post["caption"], known):
        sys.exit(f"la didascalia di {cf} non va:\n" + "\n".join(found))
    return post


def caption(post: dict, facts: dict) -> str:
    """La didascalia di una scheda senza una sua: gancio, cosa fa, il sito, poi chiusura e
    hashtag del brand pack; senza emoji, se il brand pack non ne vuole."""
    texts = brand_texts()
    site = urlsplit(facts["site"]).hostname.removeprefix("www.") if facts.get("site") else ""
    blocks = [
        f"{post['hook_text']} {post['emoji']}" if texts.emoji else post["hook_text"],
        post["what"],
        f"🔗 {site}" if site and texts.emoji else site,
        texts.closing,
        " ".join(texts.hashtags_of(facts)),
    ]
    return "\n\n".join(block for block in blocks if block)


MODEL = Model(
    name="scheda",
    carousel=lambda post: [{"kind": "copertina"}, *post["slides"]],
    reel=lambda post: [{"kind": "copertina"}, {"kind": "chi"}],
    compose=compose,
    kinds=KINDS,
)
