"""Il riferimento dei progetti HyperFrames dell'anteprima (#402): i post d'esempio di anteprima/
(uno per modello, con tutti i blocchi) composti nei loro formati, senza MP4, e una copia
versionata in anteprima/riferimento/ con cui confrontarli. Protegge il montaggio: un blocco, un
formato o un modello che cambia l'HTML, il CSS o gli asset copiati fa fallire
tests/test_reference.py con il diff; se il cambio è voluto, `build.py riferimento` riscrive la
copia."""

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

from . import brand, render
from .models import all_models
from .paths import PREVIEW

REFERENCE = PREVIEW / "riferimento"
# I file di testo si versionano interi; gli altri (immagini, suoni, font) solo come riga di
# questo elenco, con dimensione e SHA-256: il diff dice quale è cambiato senza pesare sul repo.
TEXT = {".html", ".css", ".js", ".json", ".svg", ".md", ".txt"}
BINARIES = "binari.txt"
# Il segnaposto dei font del brand pack: quelli di Auxio stanno in frontend/node_modules, che la CI
# non ha, e cambiano con npm, non col montaggio. Il riferimento controlla quali font si copiano,
# non i byte.
FONT_STAND_IN = b"segnaposto: il font vero viene da frontend/node_modules\n"


def differences(target: Path = REFERENCE) -> list[str]:
    """Cosa cambia tra i progetti dell'anteprima rigenerati adesso e il riferimento in `target`:
    un diff unificato per file di testo (file e righe), una riga per file che manca o è in più.
    Vuota se sono uguali."""
    with tempfile.TemporaryDirectory() as folder:
        now = snapshot(generate(Path(folder)))
    before = stored(target)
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


def write(target: Path = REFERENCE) -> Path:
    """Riscrive il riferimento in `target` dai progetti dell'anteprima di adesso, e lo
    restituisce: da lanciare (`build.py riferimento`) solo quando una differenza è voluta, e da
    rileggere nel diff di git."""
    with tempfile.TemporaryDirectory() as folder:
        files = snapshot(generate(Path(folder)))
    shutil.rmtree(target, ignore_errors=True)
    for name, text in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return target


def generate(out: Path) -> Path:
    """I progetti dei post d'esempio in out/<modello>/<formato>/, come `build.py sync`, ma con i
    font segnaposto e senza la musica (dipende dai brani scaricati a mano e da ffmpeg; la durata
    del reel resta in index.html)."""
    with stand_ins(out / ".font"), redirect_stdout(io.StringIO()):
        for model in all_models():
            render.prepare(model.name, PREVIEW, out / "progetti")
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
