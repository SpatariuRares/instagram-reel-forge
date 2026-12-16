"""The assets of the carousel slides, checked before a render: those the brand pack requires of its
template (`[[assets.required]]` of brand.toml, by block kind) and those a post declares slide by
slide in `assets.json` beside its copy.json (logos, icons: what its cover art or its blocks
read). The engine only checks that each file is there and not empty and names the slide and the
file; fonts, colours and logos stay the brand pack's choice.

    {"slides": {"2": ["logos/openai.com.png"], "3": ["logos/alter.png"]}}

The numbers are those of the slides of the carousel (1 is the cover); the files are relative to
the post folder and stay inside it."""

import json
import sys
from pathlib import Path

from . import brand
from .models import model_of
from .paths import post_folder

FILE = "assets.json"


def _numbers(numbers: list[int]) -> str:
    return ", ".join(str(n) for n in numbers)


def brand_problems(kinds: list[str]) -> list[str]:
    """The required assets of the brand pack missing for the carousel slides of `kinds`."""
    problems = []
    for asset in brand.current().required_assets:
        slides = [n for n, kind in enumerate(kinds, 1) if not asset.blocks or kind in asset.blocks]
        if not slides or (asset.file.is_file() and asset.file.stat().st_size):
            continue
        state = "missing" if not asset.file.is_file() else "empty"
        shown = ", ".join(kinds[n - 1] for n in slides)
        label, verb = ("slide", "needs") if len(slides) == 1 else ("slides", "need")
        problems.append(
            f"{label} {_numbers(slides)} ({shown}) {verb} {asset.file}, which is {state} "
            "(required by the brand pack)"
        )
    return problems


def post_problems(folder: Path, count: int) -> list[str]:
    """What is wrong in `assets.json` of the post in `folder`, for a carousel of `count`
    slides."""
    file = folder / FILE
    if not file.is_file():
        return []
    try:
        data = json.loads(file.read_text())
    except (OSError, json.JSONDecodeError) as error:
        return [f"{FILE}: {error}"]
    slides = data.get("slides") if isinstance(data, dict) else None
    if not isinstance(slides, dict):
        return [f"{FILE}: slides is a table of slide numbers, each with its list of files"]
    problems = []
    root = folder.resolve()
    for key, files in slides.items():
        if not key.isdigit() or not 1 <= int(key) <= count:
            problems.append(f"{FILE}: slide {key} is not a slide of the post (1–{count})")
            continue
        if not isinstance(files, list) or not all(isinstance(f, str) and f for f in files):
            problems.append(f"{FILE}: slides.{key} is a list of files")
            continue
        for name in files:
            path = (folder / name).resolve()
            if not path.is_relative_to(root):
                problems.append(f"slide {key}: {name} is outside the post folder")
            elif not path.is_file():
                problems.append(f"slide {key} needs {name}, which is missing in {folder}")
            elif not path.stat().st_size:
                problems.append(f"slide {key} needs {name}, which is empty in {folder}")
    return problems


def problems(cf: str, post: dict, content: Path | None = None) -> list[str]:
    """The asset problems of the carousel of post `cf`, composed as `post`, in `content`."""
    kinds = [slide["kind"] for slide in model_of(post).carousel(post)]
    return brand_problems(kinds) + post_problems(post_folder(cf, content), len(kinds))


def required(cf: str, post: dict, content: Path | None = None) -> None:
    """Stops with `<cf>: <problem>` lines if an asset of the carousel is missing."""
    if found := problems(cf, post, content):
        sys.exit(f"{cf}: " + f"\n{cf}: ".join(found))
