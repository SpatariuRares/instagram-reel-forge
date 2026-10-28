"""La presentatrice delle spiegazioni: una cartella per outfit, una PNG per posa o espressione
(assets/brand/presentatrice/README.md)."""

import shutil
import sys
from pathlib import Path

from .paths import ASSETS

PRESENTER = ASSETS / "brand/presentatrice"
BASE_OUTFIT = "base"
# Copertina e chiusura usano sempre «ciao» e «festeggia».
FIXED_POSES = ("ciao", "festeggia")
# Le pose nell'ordine del foglio del personaggio, tre per riga.
POSES = ("presenta", "ciao", "spiega", "indica", "pensa", "festeggia")
# Le espressioni a mezzo busto: un foglio da sei per riga, nell'ordine del foglio
# (`espressioni-<n>.*` nella cartella dell'outfit).
EXPRESSION_SHEETS = (
    ("arrabbiata", "imbarazzata", "sorpresa", "perplessa", "soddisfatta", "scarica"),
    ("ride", "sorride", "decisa", "nervosa", "scettica", "sbuffa"),
    ("telefono", "portatile", "boh", "lente", "checklist", "bacchetta"),
    ("idea", "cuori", "carica", "bandiera-rossa", "sopraffatta", "stop"),
)
EXPRESSIONS = tuple(name for sheet in EXPRESSION_SHEETS for name in sheet)


def dress(project: Path, outfit: str, poses: tuple[str, ...]) -> None:
    """Le pose della presentatrice nell'outfit del post, in assets/presenter/: tutte dallo stesso
    outfit, quindi si ferma se ne manca una invece di prenderla da un altro."""
    source = PRESENTER / outfit
    missing = [pose for pose in poses if not (source / f"{pose}.png").exists()]
    if missing:
        sys.exit(f"outfit «{outfit}» senza le pose {', '.join(missing)} ({source})")
    target = project / "assets/presenter"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("foglio.*", "espressioni-*"))
