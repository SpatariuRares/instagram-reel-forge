"""The reference of the Renderer projects of the examples: one example post per model (the
engine ones in reelforge/examples/, the brand pack ones in `[models].examples`), with all the
blocks, composed in its formats, without MP4, and a versioned copy in the `folders.reference`
folder of reelforge.toml to compare them with. The projects are the Renderer's, so the folder
names it (tests/riferimento/hyperframes/ in the test project). It protects the assembly: a
block, a format or a model that changes the HTML, the CSS or the copied assets makes the
reference test fail with the diff; if the change is intended, `reelforge reference` rewrites the
copy."""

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

# Text files are versioned whole; the others (images, sounds, fonts) only as a line of this list,
# with size and SHA-256: the diff says which one changed without weighing on the repo.
TEXT = {".html", ".css", ".js", ".json", ".svg", ".md", ".txt"}
BINARIES = "binari.txt"
# The stand-in for the brand pack fonts: those of a project may live outside the repo (in
# node_modules, which the CI may not have) and change with npm, not with the assembly. The
# reference checks which fonts are copied, not their bytes; the text of the stand-in stays this
# one, because the saved references carry its fingerprint.
FONT_STAND_IN = b"segnaposto: il font vero viene da frontend/node_modules\n"


def folder() -> Path:
    """The reference folder of the project, `folders.reference` of reelforge.toml; stops with
    ConfigError if the project declares none."""
    if paths.REFERENCE is None:
        raise ConfigError(
            "folders.reference is missing in reelforge.toml: the folder of the reference of the "
            "example projects"
        )
    return paths.REFERENCE


def differences(target: Path | None = None) -> list[str]:
    """What changes between the preview projects regenerated now and the reference in `target`:
    a unified diff per text file (files and lines), one line per file missing or extra. Empty if
    they are the same. Without `target`, the project's reference."""
    with tempfile.TemporaryDirectory() as scratch:
        now = snapshot(generate(Path(scratch)))
    before = stored(folder() if target is None else target)
    found = []
    for name in sorted(before.keys() | now.keys()):
        if name not in now:
            found.append(f"{name}: in the reference, not in the projects")
        elif name not in before:
            found.append(f"{name}: in the projects, not in the reference")
        elif before[name] != now[name]:
            found.append(
                "".join(
                    difflib.unified_diff(
                        before[name].splitlines(keepends=True),
                        now[name].splitlines(keepends=True),
                        f"reference/{name}",
                        f"projects/{name}",
                    )
                )
            )
    return found


def write(target: Path | None = None) -> Path:
    """Rewrites the reference in `target` (without, the project's) from the example projects of
    now, and returns it: to run (`reelforge reference`) only when a difference is intended, and to
    reread in the git diff."""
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
    """The projects of the example posts in the configured formats, like `reelforge sync`, but
    with stand-in fonts and without the music (it depends on tracks downloaded by hand and on
    ffmpeg; the length of the reel stays in index.html)."""
    with stand_ins(out / ".font"), redirect_stdout(io.StringIO()):
        for model in all_models():
            render.prepare(model.name, render.examples_of(model), out / "projects")
    return out / "projects"


def snapshot(projects: Path) -> dict[str, str]:
    """The files of the projects as text, by relative name: text files whole, the others as lines
    of binari.txt."""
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
    """The saved reference, by relative name; empty if there is none."""
    if not target.is_dir():
        return {}
    return {
        path.relative_to(target).as_posix(): path.read_text()
        for path in sorted(target.rglob("*"))
        if path.is_file()
    }


@contextmanager
def stand_ins(folder: Path) -> Iterator[None]:
    """Stand-in fonts with the names of the brand pack ones, and no music, while the projects are
    generated."""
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
