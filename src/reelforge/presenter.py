"""La presentatrice delle spiegazioni, se il brand pack ne ha una ([presenter] in brand.toml): una
cartella per outfit, una PNG per posa o espressione. Cartella, outfit di base, nomi di pose ed
espressioni vengono dal brand pack; i blocchi chiedono una posa per ruolo (`greet`, `celebrate`,
…), e nei loro frammenti l'immagine è `assets/presenter/<ruolo>.png`. Un brand pack senza
presentatrice funziona: i blocchi la tolgono."""

import re
import shutil
import sys
from pathlib import Path

from .brand import Presenter

# I ruoli delle pose di copertina e chiusura, sempre quelle: un punto non può usarle.
FIXED_ROLES = ("greet", "celebrate")
# L'immagine della presentatrice nei frammenti dei blocchi, per ruolo o per posa.
IMAGE = re.compile(r"assets/presenter/([\w-]+)\.png")
# Gli elementi che la mostrano: un <div> col solo <img> dentro, o l'<img> da sola.
SHOWN = (
    re.compile(r'\n?[ \t]*<div [^>]*><img [^>]*src="assets/presenter/[^"]*"[^>]*></div>'),
    re.compile(r'\n?[ \t]*<img [^>]*src="assets/presenter/[^"]*"[^>]*>'),
)


def pose(presenter: Presenter, role: str) -> str:
    """La posa del ruolo `role`; si ferma se il brand pack non la dice."""
    if role not in presenter.roles:
        sys.exit(
            f"il brand pack non dà la posa del ruolo «{role}» ([presenter.roles] di brand.toml)"
        )
    return presenter.roles[role]


def fixed_poses(presenter: Presenter) -> tuple[str, ...]:
    """Le pose di copertina e chiusura."""
    return tuple(presenter.roles[role] for role in FIXED_ROLES if role in presenter.roles)


def staged(source: str, presenter: Presenter | None) -> str:
    """Il frammento di un blocco con le pose al posto dei ruoli; senza presentatrice, senza gli
    elementi che la mostrano."""
    if presenter is None:
        for shown in SHOWN:
            source = shown.sub("", source)
        return source
    return IMAGE.sub(lambda m: f"assets/presenter/{pose(presenter, m[1])}.png", source)


def dress(project: Path, presenter: Presenter, outfit: str, poses: tuple[str, ...]) -> None:
    """Le pose della presentatrice nell'outfit del post, in assets/presenter/: tutte dallo stesso
    outfit, quindi si ferma se ne manca una invece di prenderla da un altro."""
    source = presenter.folder / outfit
    missing = [pose for pose in poses if not (source / f"{pose}.png").exists()]
    if missing:
        sys.exit(f"outfit «{outfit}» senza le pose {', '.join(missing)} ({source})")
    target = project / "assets/presenter"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("foglio.*", "espressioni-*"))
