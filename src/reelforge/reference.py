"""Il riferimento dei progetti HyperFrames degli esempi (#402): un post d'esempio per modello
(quelli del motore in reelforge/examples/, quelli del brand pack in `[models].examples`), con tutti
i blocchi, composto nei suoi formati, senza MP4, e una copia versionata nella cartella
`folders.reference` di reelforge.toml con cui confrontarli. Protegge il montaggio: un blocco, un
formato o un modello che cambia l'HTML, il CSS o gli asset copiati fa fallire il test del
riferimento con il diff; se il cambio è voluto, `reelforge riferimento` riscrive la copia."""

import difflib
import hashlib
import io
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest import mock

from . import brand, paths, render
from .config import ConfigError
from .models import all_models

# I file di testo si versionano interi; gli altri (immagini, suoni, font) solo come riga di
# questo elenco, con dimensione e SHA-256: il diff dice quale è cambiato senza pesare sul repo.
TEXT = {".html", ".css", ".js", ".json", ".svg", ".md", ".txt"}
BINARIES = "binari.txt"
# Il segnaposto dei font del brand pack: quelli di un progetto possono stare fuori dal repo (per
# Auxio in frontend/node_modules, che la CI non ha) e cambiano con npm, non col montaggio. Il
# riferimento controlla quali font si copiano, non i byte; il testo del segnaposto resta questo,
# perché i riferimenti salvati ne hanno l'impronta.
FONT_STAND_IN = b"segnaposto: il font vero viene da frontend/node_modules\n"


def folder() -> Path:
    """La cartella del riferimento del progetto, `folders.reference` di reelforge.toml; si ferma
    con ConfigError se il progetto non ne dichiara una."""
    if paths.REFERENCE is None:
        raise ConfigError(
            "manca folders.reference in reelforge.toml: la cartella del riferimento dei progetti "
            "degli esempi"
        )
    return paths.REFERENCE


def differences(target: Path | None = None) -> list[str]:
    """Cosa cambia tra i progetti dell'anteprima rigenerati adesso e il riferimento in `target`:
    un diff unificato per file di testo (file e righe), una riga per file che manca o è in più.
    Vuota se sono uguali. Senza `target`, il riferimento del progetto."""
    with tempfile.TemporaryDirectory() as scratch:
        now = snapshot(generate(Path(scratch)))
    before = stored(folder() if target is None else target)
    found = []
    for name in sorted(before.keys() | now.keys()):
        if name not in now:
            found.append(f"{name}: c'è nel riferimento, non nei progetti")
        elif name not in before:
            found.append(f"{name}: c'è nei progetti, non nel riferimento")
        elif before[name] != now[name]:
            found.append(
                "".join(
                    difflib.unified_diff(
                        before[name].splitlines(keepends=True),
                        now[name].splitlines(keepends=True),
                        f"riferimento/{name}",
                        f"progetti/{name}",
                    )
                )
            )
    return found


def write(target: Path | None = None) -> Path:
    """Riscrive il riferimento in `target` (senza, quello del progetto) dai progetti degli
    esempi di adesso, e lo restituisce: da lanciare (`reelforge riferimento`) solo quando una
    differenza è voluta, e da rileggere nel diff di git."""
    target = folder() if target is None else target
    with tempfile.TemporaryDirectory() as scratch:
        files = snapshot(generate(Path(scratch)))
    shutil.rmtree(target, ignore_errors=True)
    for name, text in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return target


def generate(out: Path) -> Path:
    """I progetti dei post d'esempio in out/<modello>/<formato>/, come `reelforge sync`, ma con i
    font segnaposto e senza la musica (dipende dai brani scaricati a mano e da ffmpeg; la durata
    del reel resta in index.html)."""
    with stand_ins(out / ".font"), redirect_stdout(io.StringIO()):
        for model in all_models():
            render.prepare(model.name, render.examples_of(model), out / "progetti")
    return out / "progetti"


def snapshot(projects: Path) -> dict[str, str]:
    """I file dei progetti come testo, per nome relativo: i file di testo interi, gli altri come
    righe di binari.txt."""
    texts, binaries = {}, []
    for path in sorted(p for p in projects.rglob("*") if p.is_file()):
        name = path.relative_to(projects).as_posix()
        if path.suffix in TEXT:
            texts[name] = path.read_text()
        else:
            data = path.read_bytes()
            binaries.append(f"{name}  {len(data)}  {hashlib.sha256(data).hexdigest()}\n")
    return texts | {BINARIES: "".join(binaries)}


def stored(target: Path) -> dict[str, str]:
    """Il riferimento salvato, per nome relativo; vuoto se non c'è."""
    if not target.is_dir():
        return {}
    return {
        path.relative_to(target).as_posix(): path.read_text()
        for path in sorted(target.rglob("*"))
        if path.is_file()
    }


@contextmanager
def stand_ins(folder: Path) -> Iterator[None]:
    """Font segnaposto con i nomi di quelli del brand pack, e niente musica, finché si generano i
    progetti."""
    folder.mkdir(parents=True)
    pack = brand.current()
    fonts = tuple(replace(font, file=folder / font.file.name) for font in pack.fonts)
    for font in fonts:
        font.file.write_bytes(FONT_STAND_IN)
    with (
        mock.patch.object(brand, "current", lambda: replace(pack, fonts=fonts)),
        mock.patch.object(render, "music", lambda *_: None),
    ):
        yield
