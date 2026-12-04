"""A made-up company and explainer, a fake brand pack and its modules, for the engine tests; and
the command line run in a folder of a test."""

import contextlib
import io
import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelforge import brand, cli, config

FACTS = [{"url": "https://www.dati.example/stock-option", "fact": "Le aziende sono 1.200 nel 2026"}]
FIGURE = {
    "tag": "In numeri",
    "title": "Quante sono",
    "value": "1.200",
    "label": "aziende con un piano",
    "source": "https://www.dati.example/stock-option",
    "pose": "presenta",
}


def company(*slides: dict, photos: tuple[str, ...] = ()) -> dict:
    """A composed post for a made-up company, with one research fact."""
    post = {
        "name": "Officine Lumen",
        "research": [
            {"url": "https://lumen.example/", "fact": "Lampade con 3 sensori, in 12 paesi"}
        ],
        "photos": list(photos),
    }
    return post | ({"slides": list(slides)} if slides else {})


def write_post(folder: Path, cf: str, state: str = "") -> None:
    """The texts of a profile post (the default model of the test brand pack) in
    content/<state>/<cf>/, as `reelforge facts` and the skills write them; without a state directly
    in `folder`, like an example of examples/."""
    target = folder / state / cf
    target.mkdir(parents=True)
    facts = {
        "name": "Officine Lumen",
        "site": "https://www.lumen.example/",
        "research": [{"url": "https://www.lumen.example/", "fact": "Lampade con 3 sensori"}],
    }
    copy = {
        "hook": "Lampade che si accendono da sole? Ecco come. 💡",
        "emoji": "💡",
        "what": "Officine Lumen fa lampade che si accendono quando entri.",
        "slides": [{"kind": "who"}],
    }
    (target / "facts.json").write_text(json.dumps(facts, ensure_ascii=False))
    (target / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))


# A fake brand pack: another name, other tokens and fonts, no presenter.
FAKE_TOML = """\
[identity]
name = "Lanterna"
mark = "marca/segno.svg"

[style]
tokens = "marca/colori.css"
sfx = "marca/suoni"

[style.fonts.display]
family = "Lanterna Grotesk"
file = "marca/font/lanterna-grotesk.woff2"
weight = "300 800"

[style.fonts.body]
family = "Lanterna Text"
file = "marca/font/lanterna-text.woff2"
weight = "400"
"""
FAKE_MARK = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">
  <circle fill="var(--mark-fill)" cx="5" cy="5" r="4" />
</svg>
"""
FAKE_TOKENS = """\
:root {
  --color-accent: #2a6fdb;
  --color-bg: #fefefe;
  --font-display: 'Lanterna Grotesk', serif;
}
"""


def write_fake_brand(root: Path) -> Path:
    """A fake brand pack in `root/marca`, with its files; returns the folder."""
    folder = root / "marca"
    (folder / "font").mkdir(parents=True)
    (folder / "suoni").mkdir()
    (folder / "brand.toml").write_text(FAKE_TOML)
    (folder / "segno.svg").write_text(FAKE_MARK)
    (folder / "colori.css").write_text(FAKE_TOKENS)
    (folder / "font/lanterna-grotesk.woff2").write_bytes(b"grotesk")
    (folder / "font/lanterna-text.woff2").write_bytes(b"text")
    (folder / "suoni/pop.mp3").write_bytes(b"pop")
    return folder


# A brand pack package outside the engine and outside the brand pack folder, like auxio.cover: the
# cover art and a rule that refuses a word in the caption.
FAKE_MODULES = {
    "__init__.py": "",
    "cover.py": "def art(project, post, cf, content):\n    pass\n",
    "rules.py": (
        "def caption_problems(caption, facts):\n"
        '    return ["fakepack.rules: no «vietato»"] if "vietato" in caption else []\n'
    ),
}


def write_fake_modules(folder: Path) -> None:
    """The package `fakepack` in `folder`, with the modules of FAKE_MODULES."""
    package = folder / "fakepack"
    package.mkdir(parents=True)
    for name, code in FAKE_MODULES.items():
        (package / name).write_text(code)


def name_fake_modules(pack: Path) -> None:
    """The brand.toml of `pack` names fakepack for [cover] art and [texts] rules ([texts] is its
    last table)."""
    toml = pack / "brand.toml"
    toml.write_text(
        toml.read_text() + 'rules = ["fakepack.rules"]\n\n[cover]\nart = "fakepack.cover"\n'
    )


def importable(test: unittest.TestCase, folder: Path, module: str, code: str | None = None) -> None:
    """The module `module` looked for in `folder` while `test` runs: `folder` (made if missing) in
    front of sys.path, as python_path puts it, with `module`.py holding `code`, if given; the
    imported module is forgotten afterwards."""
    folder.mkdir(exist_ok=True)
    if code is not None:
        (folder / f"{module}.py").write_text(code)
    rest = [entry for entry in sys.path if entry != str(folder)]
    test.enterContext(mock.patch.object(sys, "path", [str(folder), *rest]))
    test.addCleanup(sys.modules.pop, module, None)


def work_in(test: unittest.TestCase, folder: Path) -> None:
    """`folder` the current folder while `test` runs, with the configuration read again from it
    (config.project reads it once per process) and forgotten afterwards."""
    test.enterContext(contextlib.chdir(folder))
    config.project.cache_clear()
    test.addCleanup(config.project.cache_clear)


def run_cli(*argv: str) -> tuple[str, object]:
    """What `reelforge <argv>` prints and its exit code: 0 when it ends without stopping, the
    message when it stops with one."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        try:
            cli.main(list(argv))
        except SystemExit as stop:
            return printed.getvalue(), stop.code
    return printed.getvalue(), 0


def audio_brand(test: unittest.TestCase) -> None:
    """An explicitly configured Brand for pure Scene Plan/Renderer timing tests (no asset I/O)."""
    pack = replace(
        brand.current(),
        sfx=Path("/brand/sfx"),
        sfx_roles={
            "sticker": "chime.wav",
            "name": "impact.wav",
            "pose": "chime.wav",
            "cut": "swish.wav",
        },
    )
    test.enterContext(mock.patch.object(brand, "current", lambda: pack))
