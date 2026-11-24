"""Il confine del motore (#407, #410, #411): il pacchetto reelforge, coi suoi blocchi, formati,
esempi e asset, non sa niente di un progetto che lo usa. Non nomina l'Italia, le regioni o il
Registro (erano di Auxio, il primo progetto), non importa niente fuori da sé e dalla libreria
standard (tranne le dipendenze in più di outfit), e importarlo non ha effetti: la configurazione
si legge al primo uso, non all'import, e non dipende dalla cartella da cui lo si importa.

Dall'altra parte del confine, che un progetto importi solo l'API pubblica (reelforge.api) lo
controlla il progetto (per Auxio social/tests/test_boundary.py)."""

import ast
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "reelforge"
# Le dipendenze in più di outfit.py (`instagram-reel-forge[outfit]`), importate solo lì dentro.
EXTRAS = {"numpy", "PIL"}
# L'Italia (anche «italiana», «Italy»), le regioni (anche «regione», `region_key`) e il Registro.
PROJECT_WORDS = re.compile(r"itali|italy|region|registro", re.IGNORECASE)


def _top(module: str) -> str:
    return module.split(".")[0]


def imported(source: str, package: str = "") -> list[str]:
    """I moduli che `source` importa, coi relativi risolti dentro `package` (il pacchetto del
    file, vuoto per un modulo in cima). `from x import y` conta come `x.y`: y può essere un
    modulo."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".")
                parts = parts[: len(parts) - node.level + 1]
                base = ".".join([*parts, *([base] if base else [])])
            found += [f"{base}.{alias.name}" for alias in node.names]
    return found


def outside_imports(source: str, package: str = "reelforge") -> list[str]:
    """Gli import di un file del motore che escono dal motore e dalla libreria standard."""
    allowed = set(sys.stdlib_module_names) | {"reelforge"} | EXTRAS
    return [m for m in imported(source, package) if _top(m) not in allowed]


def _package(path: Path) -> str:
    """Il pacchetto di un file del motore, per risolvere i suoi import relativi."""
    return ".".join(("reelforge", *path.relative_to(PACKAGE).parent.parts))


def engine_files() -> list[Path]:
    """Tutti i file del motore: il pacchetto coi suoi blocchi, formati, esempi e asset."""
    return [
        path
        for path in sorted(PACKAGE.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    ]


class EngineBoundaryTest(unittest.TestCase):
    def test_the_engine_says_nothing_of_italy_its_regions_or_the_registry(self) -> None:
        files = engine_files()
        self.assertIn(PACKAGE / "render.py", files)
        self.assertIn(PACKAGE / "blocks/copertina/carousel.html", files)
        self.assertIn(PACKAGE / "formats/reel/index.html", files)
        self.assertIn(PACKAGE / "examples/spiegazione/copy.json", files)
        for path in files:
            text = path.read_bytes().decode("utf-8", "ignore")
            for n, line in enumerate(text.splitlines(), start=1):
                if found := PROJECT_WORDS.search(line):
                    with self.subTest(f"{path.relative_to(PACKAGE)}:{n}"):
                        self.fail(f"«{found.group(0)}»: {line.strip()}")

    def test_the_engine_imports_nothing_outside_itself_and_the_standard_library(self) -> None:
        files = [path for path in engine_files() if path.suffix == ".py"]
        self.assertIn(PACKAGE / "cli.py", files)
        self.assertIn(PACKAGE / "blocks/punto/__init__.py", files)
        for path in files:
            with self.subTest(str(path.relative_to(PACKAGE))):
                self.assertEqual(outside_imports(path.read_text(), _package(path)), [])

    def test_only_outfit_uses_the_extra_dependencies(self) -> None:
        for path in (p for p in engine_files() if p.suffix == ".py" and p.name != "outfit.py"):
            with self.subTest(str(path.relative_to(PACKAGE))):
                found = imported(path.read_text(), _package(path))
                self.assertEqual([m for m in found if _top(m) in EXTRAS], [])

    def test_importing_the_engine_reads_no_config_and_has_no_side_effects(self) -> None:
        # Da una cartella senza reelforge.toml sopra: la configurazione si legge al primo uso.
        with tempfile.TemporaryDirectory() as away:
            done = subprocess.run(
                [sys.executable, "-c", "import reelforge.api, reelforge.cli"],
                cwd=away,
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
        self.assertEqual(done.returncode, 0, done.stderr)


class BoundaryCheckerTest(unittest.TestCase):
    """Il controllo del confine si accorge di un import che lo attraversa."""

    def test_an_import_of_a_project_from_the_engine_is_caught(self) -> None:
        self.assertEqual(
            outside_imports("from auxio.names import POST_NAME\n"), ["auxio.names.POST_NAME"]
        )
        self.assertEqual(outside_imports("import publishing.queue\n"), ["publishing.queue"])
        self.assertEqual(outside_imports("import build\n"), ["build"])

    def test_relative_and_standard_imports_stay_inside(self) -> None:
        self.assertEqual(outside_imports("from .. import Block\n", "reelforge.blocks.punto"), [])
        self.assertEqual(outside_imports("from . import render\n", "reelforge"), [])
        self.assertEqual(outside_imports("import json\nfrom pathlib import Path\n"), [])
        self.assertEqual(outside_imports("from reelforge.blocks import CATALOG\n"), [])


if __name__ == "__main__":
    unittest.main()
