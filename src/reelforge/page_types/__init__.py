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

The brand pack can override these fields, but for the description and the post type that only
init reads, with the `[preset]` table of brand.toml: a field it sets replaces the engine one (a
list the whole list), the others keep the engine value. The
project resolves its preset once, engine preset and override, when reelforge.toml is loaded
(config.py), and `reelforge info --json` gives it to the skills as `page.preset`. The files are
read on first use, never on import.
"""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from functools import cache
from pathlib import Path

FOLDER = Path(__file__).parent
# The page type of a project that does not choose one (init).
DEFAULT = "educational"
# The formats a page can produce (`page.formats`, and the `formats` of a preset): the reel, the
# carousel and the single image.
FORMATS = ("reel", "carousel", "image")
# The fields the [preset] table of a brand pack can override. The description and the post type
# are read by init, before the brand pack exists: an override of them would change nothing.
OVERRIDABLE = ("model", "formats", "critiques", "copy_rules", "metric")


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


def known_formats(formats: object) -> bool:
    """Whether `formats` is a list of FORMATS, not empty and without repeats."""
    return (
        isinstance(formats, list)
        and bool(formats)
        and all(f in FORMATS for f in formats)
        and len(set(formats)) == len(formats)
    )


def resolved(page_type: str, override: object = None) -> Preset:
    """The preset of `page_type`, one of names(), with the fields of `override` (the [preset]
    table of the brand pack, as written) in place of the engine ones, a list replacing the whole
    list: the one place a project's preset comes from, and the one place its override is checked.
    A field the brand pack cannot override (OVERRIDABLE), or a value of the wrong kind, is a
    ValueError that names it."""
    if override is None:
        override = {}
    if not isinstance(override, Mapping):
        raise ValueError("preset is a table of the Page Type Preset fields to override")
    kinds = {field.name: field.type for field in fields(Preset) if field.name in OVERRIDABLE}
    changes = {}
    for key, value in override.items():
        if key not in kinds:
            raise ValueError(
                f"preset.{key} is not a field of the Page Type Preset a brand pack overrides, "
                f"which are {', '.join(kinds)}"
            )
        if key == "formats":
            if not known_formats(value):
                raise ValueError(
                    f"preset.formats is a list without repeats among {', '.join(FORMATS)}"
                )
            changes[key] = tuple(value)
        elif kinds[key] is str:
            if not _filled(value):
                raise ValueError(f"preset.{key} is a non-empty string")
            changes[key] = value
        else:
            if not isinstance(value, list) or not all(_filled(item) for item in value):
                raise ValueError(f"preset.{key} is a list of non-empty strings")
            changes[key] = tuple(value)
    return replace(presets()[page_type], **changes)


def _filled(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())
