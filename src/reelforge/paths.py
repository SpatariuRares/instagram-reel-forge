"""The folders and the file names. The project's ones (content, renders, examples, brand pack,
states, reference) come from reelforge.toml (config.py), read on first use and not on import:
importing the engine reads nothing. The engine's ones (blocks, formats, examples, assets)
are package data, next to its modules."""

import re
from pathlib import Path

from .config import project

PACKAGE = Path(__file__).resolve().parent
# The catalog of the blocks (one folder per block, the reelforge.blocks package) and the page of
# the two formats, carousel and reel, with the rules shared by the blocks: both with their
# templates in a folder per Renderer (`formats/reel/hyperframes/`).
BLOCKS = PACKAGE / "blocks"
FORMATS = PACKAGE / "formats"
# One example post per engine model, with all the blocks: `reelforge sync` renders them in
# out/preview/. Those of the brand pack models come with the brand pack (`[models].examples`).
PREVIEW = PACKAGE / "examples"
# The fixed sources of the engine blocks: the shared CSS (base.css) and the sound effects
# (audio/sfx/, those of a brand pack that declares none of its own).
ASSETS = PACKAGE / "assets"
# The project folders, from reelforge.toml, read when needed (`paths.CONTENT`):
# - BRAND, the brand pack (brand.toml, read by brand.py): name and logo, tokens, fonts, sounds and
#   the presenter;
# - CONTENT, what is not regenerated: for each post copy.json (the approved texts) and facts.json
#   (the data and the research, with the URLs of the sources), usually a separate git repo, with
#   its commits;
# - DRAFTS, APPROVED, PUBLISHED (STATES, in this order): each post sits in a folder of its state,
#   the texts still to approve, the approved ones waiting to go out, the published ones;
# - OUT, what is regenerated from content/ and the models, not versioned: the HyperFrames
#   projects and the renders;
# - EXAMPLES, the trial posts (a test case for a check, a model to try): texts and renders
#   together in examples/<name>/, never in content/ or out/ with the real posts (--example);
# - REFERENCE, optional (None without), the versioned copy of the example projects that
#   reference.py compares them with.
_FROM_CONFIG = {
    "BRAND": lambda config: config.brand,
    "CONTENT": lambda config: config.content,
    "DRAFTS": lambda config: config.drafts,
    "APPROVED": lambda config: config.approved,
    "PUBLISHED": lambda config: config.published,
    "STATES": lambda config: config.states,
    "OUT": lambda config: config.renders,
    "EXAMPLES": lambda config: config.examples,
    "REFERENCE": lambda config: config.reference,
}


def __getattr__(name: str) -> object:
    """The project folders, from reelforge.toml on first use (PEP 562)."""
    if name in _FROM_CONFIG:
        return _FROM_CONFIG[name](project())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def post_folder(cf: str, content: Path | None = None) -> Path:
    """The folder of the post `cf` (an identifier or a slug), inside the folder of its state.
    Without one, the folder directly in `content` (the project's, without): the trial posts of
    examples/ have no states."""
    content = project().content if content is None else content
    for state in project().states:
        if (folder := content / state / cf).is_dir():
            return folder
    return content / cf


def post_folders(content: Path | None = None) -> list[Path]:
    """The folders of all the posts (those with copy.json), of every state, in `content` (the
    project's, without)."""
    content = project().content if content is None else content
    patterns = ["*/copy.json", *(f"{state}/*/copy.json" for state in project().states)]
    return sorted(copy.parent for pattern in patterns for copy in content.glob(pattern))
