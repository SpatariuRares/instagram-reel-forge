"""Foto: una foto dei Dati comunicati a tutta pagina, mai dal sito, con la didascalia facoltativa,
su nero. Solo nel carosello."""

import shutil
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from reelforge.config import project

from .. import Block, Check, Fill, standard_fill

# La foto d'esempio del frammento, che `reelforge sync` copia nell'anteprima.
EXAMPLE = "assets/photo-1.jpg"


def problems(slide: dict, check: Check) -> list[str]:
    if slide["photo"] in range(1, len(check.photos) + 1):
        return []
    if check.photos:
        return [
            f"{check.where}: «photo» è il numero di una delle {len(check.photos)} foto dei "
            "Dati comunicati"
        ]
    return [f"{check.where}: la startup non ha foto nei Dati comunicati"]


def fill(source: str, slide: dict, fill: Fill) -> str:
    """La foto scaricata nel progetto, accanto alle altre parti. Una foto senza schema è un file
    del progetto, relativo alla cartella di reelforge.toml, come quella di un esempio."""
    url = fill.post["photos"][slide["photo"] - 1]
    name = f"photo-{slide['photo']}{Path(urlsplit(url).path).suffix}"
    target = fill.project / "assets" / name
    if urlsplit(url).scheme:
        with urllib.request.urlopen(url, timeout=60) as response:
            target.write_bytes(response.read())
    else:
        shutil.copy(project().root / url, target)
    return standard_fill(source, slide, fill).replace(EXAMPLE, f"assets/{name}")


BLOCK = Block(name="foto", theme="nero", fields=("photo",), problems=problems, fill=fill)
