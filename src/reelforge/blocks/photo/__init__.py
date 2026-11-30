"""Foto («photo»): a photo from the facts of the post (`photos`), full page, with the optional
caption, on `nero`. Carousel only."""

import shutil
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from reelforge.config import project

from .. import Block, Check, Fill, standard_fill

# The sample photo of the fragment, which `reelforge sync` copies into the preview.
EXAMPLE = "assets/photo-1.jpg"


def problems(slide: dict, check: Check) -> list[str]:
    if slide["photo"] in range(1, len(check.photos) + 1):
        return []
    if check.photos:
        return [
            f"{check.where}: «photo» is the number of one of the {len(check.photos)} photos in "
            "the facts"
        ]
    return [f"{check.where}: the post has no photos in its facts"]


def fill(source: str, slide: dict, fill: Fill) -> str:
    """The photo downloaded into the project, next to the other parts. A photo without a scheme
    is a project file, relative to the folder of reelforge.toml, like the one of an example."""
    url = fill.post["photos"][slide["photo"] - 1]
    name = f"photo-{slide['photo']}{Path(urlsplit(url).path).suffix}"
    target = fill.project / "assets" / name
    if urlsplit(url).scheme:
        with urllib.request.urlopen(url, timeout=60) as response:
            target.write_bytes(response.read())
    else:
        shutil.copy(project().root / url, target)
    return standard_fill(source, slide, fill).replace(EXAMPLE, f"assets/{name}")


BLOCK = Block(name="photo", theme="nero", fields=("photo",), problems=problems, fill=fill)
