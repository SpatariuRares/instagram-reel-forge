"""«scheda» («card»), the model of the test brand pack: the card of a company with the engine
blocks the explainer does not use (chi, numero, fatto, foto, domanda, lista), so the example of
the model shows them all in the preview and in the reference. The carousel has the cover and the
slides of copy.json, with their backgrounds; the reel the cover and chi. The same contract as a
real brand pack model: a file with MODEL, which imports only the public API of the engine."""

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

# The texts the copy.json of a card always has.
FIELDS = ("hook", "emoji", "what", "slides")
# The blocks the slides of copy.json can pick.
KINDS = ("chi", "numero", "fatto", "foto", "domanda", "lista")


def compose(cf: str, folder: Path, copy: dict) -> dict:
    """The card from its folder: copy.json with the facts (name, research, photos), the slides
    with their backgrounds and the caption. Stops with the rules that do not hold."""
    missing = [field for field in FIELDS if not copy.get(field)]
    if missing:
        sys.exit(f"copy.json of {cf} without {', '.join(missing)}")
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
            problems.append(f"{where}: unknown kind, they are {', '.join(KINDS)}")
            continue
        problems += CATALOG[slide["kind"]].problems_of(
            slide, Check(where, research, post["photos"])
        )
    if problems:
        sys.exit(f"the slides of {cf} do not work:\n" + "\n".join(problems))
    for slide, theme in zip(slides, slide_themes(slides), strict=True):
        slide["theme"] = theme
    post["slides"] = slides
    post["hook_text"] = hook_text(post["hook"])
    if "caption" not in post:
        post["caption"] = caption(post, known)
    if found := caption_problems(post["caption"], known):
        sys.exit(f"the caption of {cf} does not work:\n" + "\n".join(found))
    return post


def caption(post: dict, facts: dict) -> str:
    """The caption of a card without its own: hook, what it does, the website, then closing and
    hashtags of the brand pack; without emoji, if the brand pack wants none."""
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
