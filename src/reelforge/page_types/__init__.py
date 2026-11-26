"""The Page Type Presets: what each page type of `[page] type` switches, as engine data. One TOML
file per page type in this folder, named after it (educational.toml), with the fields of Preset.
The page types the engine accepts are the files here: adding a page type is adding a file, never a
branch in the code.

    description = "One subject explained per post: …"   # one line, shown by init
    model = "spiegazione"          # the default model of the posts
    post_type = "explainer"        # the post type init declares, with that model
    formats = ["reel", "carousel"] # the formats when page.formats is not set
    critiques = ["copywriter", …]  # the critiques the skills run, in order
    copy_rules = ["The hook …"]    # the copy rules of the page type, for the copywriter
    metric = "saves"               # the main metric: what the page cares about

The project resolves its preset once, when reelforge.toml is loaded (config.py), and
`reelforge info --json` gives it to the skills as `page.preset`. The files are read on first use,
never on import.
"""

import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

FOLDER = Path(__file__).parent
# The page type of a project that does not choose one (init).
DEFAULT = "educational"


@dataclass(frozen=True)
class Preset:
    """What a page type switches: the fields of its TOML file, in that order."""

    description: str
    model: str
    post_type: str
    formats: tuple[str, ...]
    critiques: tuple[str, ...]
    copy_rules: tuple[str, ...]
    metric: str


@cache
def presets() -> dict[str, Preset]:
    """The shipped presets by page type, in the order of their file names."""
    found = {}
    for file in sorted(FOLDER.glob("*.toml")):
        data = tomllib.loads(file.read_text())
        found[file.stem] = Preset(
            **{
                key: tuple(value) if isinstance(value, list) else value
                for key, value in data.items()
            }
        )
    return found


def names() -> tuple[str, ...]:
    """The page types the engine accepts: those with a preset."""
    return tuple(presets())


def resolved(page_type: str) -> Preset:
    """The preset of `page_type`, one of names(): the one place a project's preset comes from."""
    return presets()[page_type]
