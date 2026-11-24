"""Il confine del motore (#407, #410). Tre parti, e il motore è quella che #411 porta nel suo repo:

- il motore: il pacchetto auxio_social/, i suoi blocchi (social/blocks/) e i suoi formati
  (social/formats/). Non sa niente dell'Italia, delle regioni o del Registro, e non importa niente
  di Auxio: né il suo codice (auxio/), né la pubblicazione (publishing/), né build.py. Di Auxio
  sa solo quello che dicono reelforge.toml e il brand pack;
- il brand pack e gli adattatori di Auxio: social/assets/brand/ e social/auxio/;
- la pubblicazione: social/publishing/ (coda, bucket, calendario, programma, modifiche, studio,
  flusso, controllo del giorno dopo, statistiche, promo) e build.py, la porta d'ingresso di Auxio.

Le ultime due importano del motore solo la sua API pubblica, auxio_social.api: mai un modulo
interno. E importare il motore non ha effetti: la configurazione si legge al primo uso, non
all'import, e non dipende dalla cartella da cui lo si importa."""

import ast
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SOCIAL = Path(__file__).resolve().parent.parent
# I pacchetti del motore: tutto quello che sta sotto questi nomi è del motore.
ENGINE = ("auxio_social", "blocks")
# L'API pubblica del motore, la sola cosa che Auxio ne importa.
API = "auxio_social.api"
# I pacchetti e i moduli di Auxio, che il motore non importa mai.
AUXIO_PACKAGES = ("auxio", "publishing", "build")
# L'Italia (anche «italiana», «Italy»), le regioni (anche «regione», `region_key`) e il Registro.
AUXIO = re.compile(r"itali|italy|region|registro", re.IGNORECASE)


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


def engine_crossings(source: str, package: str = "") -> list[str]:
    """Gli import di un file del motore che escono verso Auxio: il codice, la pubblicazione o
    build.py."""
    return [m for m in imported(source, package) if _top(m) in AUXIO_PACKAGES]


def internal_imports(source: str, package: str = "") -> list[str]:
    """Gli import di un file di Auxio che entrano nel motore da una porta che non è l'API."""
    return [
        m
        for m in imported(source, package)
        if _top(m) in ENGINE and m != API and not m.startswith(f"{API}.")
    ]


def _package(path: Path) -> str:
    """Il pacchetto di un file sotto social/, per risolvere i suoi import relativi."""
    return ".".join(path.relative_to(SOCIAL).parent.parts)


def _python(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*.py") if "__pycache__" not in p.parts)


def engine_files() -> list[Path]:
    """Tutti i file del motore: il pacchetto, i blocchi e i formati."""
    return [
        path
        for folder in ENGINE + ("formats",)
        for path in sorted((SOCIAL / folder).rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    ]


def auxio_python() -> list[Path]:
    """Il Python di Auxio: il suo codice, il brand pack, la pubblicazione e build.py."""
    return [
        *_python(SOCIAL / "auxio"),
        *_python(SOCIAL / "assets" / "brand"),
        *_python(SOCIAL / "publishing"),
        SOCIAL / "build.py",
    ]


class EngineBoundaryTest(unittest.TestCase):
    def test_the_engine_says_nothing_of_italy_its_regions_or_the_registry(self) -> None:
        files = engine_files()
        self.assertIn(SOCIAL / "auxio_social/render.py", files)
        self.assertIn(SOCIAL / "blocks/copertina/carousel.html", files)
        self.assertIn(SOCIAL / "formats/reel/index.html", files)
        for path in files:
            text = path.read_bytes().decode("utf-8", "ignore")
            for n, line in enumerate(text.splitlines(), start=1):
                if found := AUXIO.search(line):
                    with self.subTest(f"{path.relative_to(SOCIAL)}:{n}"):
                        self.fail(f"«{found.group(0)}»: {line.strip()}")

    def test_the_engine_imports_nothing_of_auxio_nor_of_the_publishing(self) -> None:
        files = [path for path in engine_files() if path.suffix == ".py"]
        self.assertIn(SOCIAL / "auxio_social/cli.py", files)
        for path in files:
            with self.subTest(str(path.relative_to(SOCIAL))):
                self.assertEqual(engine_crossings(path.read_text(), _package(path)), [])

    def test_the_publishing_is_not_in_the_engine(self) -> None:
        for name in ("queue", "bucket", "schedule", "studio", "insights", "promo", "flow"):
            with self.subTest(name):
                self.assertFalse((SOCIAL / "auxio_social" / f"{name}.py").exists())
                self.assertTrue((SOCIAL / "publishing" / f"{name}.py").is_file())

    def test_auxio_imports_only_the_public_api_of_the_engine(self) -> None:
        files = auxio_python()
        self.assertIn(SOCIAL / "publishing/queue.py", files)
        self.assertIn(SOCIAL / "auxio/cover.py", files)
        self.assertIn(SOCIAL / "assets/brand/blocks/gancio/__init__.py", files)
        for path in files:
            with self.subTest(str(path.relative_to(SOCIAL))):
                self.assertEqual(internal_imports(path.read_text(), _package(path)), [])

    def test_importing_the_engine_reads_no_config_and_has_no_side_effects(self) -> None:
        # Da una cartella senza reelforge.toml sopra: la configurazione si legge al primo uso.
        with tempfile.TemporaryDirectory() as away:
            done = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import sys; sys.path.insert(0, sys.argv[1]); import auxio_social.api",
                    str(SOCIAL),
                ],
                cwd=away,
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
        self.assertEqual(done.returncode, 0, done.stderr)


class BoundaryCheckerTest(unittest.TestCase):
    """Il controllo del confine si accorge di un import che lo attraversa."""

    def test_an_internal_import_of_the_engine_from_auxio_is_caught(self) -> None:
        self.assertEqual(
            internal_imports("from auxio_social.paths import post_folder\n"),
            ["auxio_social.paths.post_folder"],
        )
        self.assertEqual(internal_imports("import blocks\n"), ["blocks"])
        self.assertEqual(
            internal_imports("from auxio_social import render\n"), ["auxio_social.render"]
        )
        self.assertEqual(internal_imports("from auxio_social.api import post_folder\n"), [])
        self.assertEqual(internal_imports("from auxio_social import api\n"), [])

    def test_an_import_of_auxio_from_the_engine_is_caught_also_when_relative(self) -> None:
        self.assertEqual(
            engine_crossings("from auxio.names import POST_NAME\n"), ["auxio.names.POST_NAME"]
        )
        self.assertEqual(engine_crossings("import publishing.queue\n"), ["publishing.queue"])
        self.assertEqual(engine_crossings("from .. import Block\n", "blocks.punto"), [])
        self.assertEqual(engine_crossings("from . import render\n", "auxio_social"), [])


if __name__ == "__main__":
    unittest.main()
