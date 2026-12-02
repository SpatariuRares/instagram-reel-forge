"""The engine boundary: the reelforge package, with its blocks, formats, examples and assets,
knows nothing of a project that uses it. It does not name the country, the regions or the company
registry of the first project that used it, it imports nothing outside itself and the standard
library (except the extra dependencies of the sheet cutters), and importing it has no side
effects: the configuration is read on first use, not on import, and does not depend on the folder
it is imported from.

On the other side of the boundary, the project itself checks that it imports only the supported
surfaces (reelforge.api and reelforge.cli_extension)."""

import ast
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "reelforge"
# The extra dependencies of outfit.py, mouths.py, eyelids.py, import_mascot.py and the presenter
# track step, visemes.py (`instagram-reel-forge[outfit]`), imported only in those: render only
# reads the track.
CUTTERS = ("outfit.py", "mouths.py", "visemes.py", "eyelids.py", "import_mascot.py")
EXTRAS = {"numpy", "PIL"}
# The country of the first project (in English or Italian, any inflection), the regions (also
# `region_key`) and its company registry.
PROJECT_WORDS = re.compile(r"itali|italy|region|registro", re.IGNORECASE)


def _top(module: str) -> str:
    return module.split(".")[0]


def imported(source: str, package: str = "") -> list[str]:
    """The modules `source` imports, with the relative ones resolved inside `package` (the
    file's package, empty for a top-level module). `from x import y` counts as `x.y`: y may be a
    module."""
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
    """The imports of an engine file that go outside the engine and the standard library."""
    allowed = set(sys.stdlib_module_names) | {"reelforge"} | EXTRAS
    return [m for m in imported(source, package) if _top(m) not in allowed]


def _package(path: Path) -> str:
    """The package of an engine file, to resolve its relative imports."""
    return ".".join(("reelforge", *path.relative_to(PACKAGE).parent.parts))


def engine_files() -> list[Path]:
    """All the engine files: the package with its blocks, formats, examples and assets."""
    return [
        path
        for path in sorted(PACKAGE.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    ]


class EngineBoundaryTest(unittest.TestCase):
    def test_the_engine_says_nothing_of_italy_its_regions_or_the_registry(self) -> None:
        files = engine_files()
        self.assertIn(PACKAGE / "render.py", files)
        self.assertIn(PACKAGE / "blocks/cover/hyperframes/carousel.html", files)
        self.assertIn(PACKAGE / "formats/reel/hyperframes/index.html", files)
        self.assertIn(PACKAGE / "examples/explainer/copy.json", files)
        for path in files:
            text = path.read_bytes().decode("utf-8", "ignore")
            for n, line in enumerate(text.splitlines(), start=1):
                if found := PROJECT_WORDS.search(line):
                    with self.subTest(f"{path.relative_to(PACKAGE)}:{n}"):
                        self.fail(f"«{found.group(0)}»: {line.strip()}")

    def test_the_engine_imports_nothing_outside_itself_and_the_standard_library(self) -> None:
        files = [path for path in engine_files() if path.suffix == ".py"]
        self.assertIn(PACKAGE / "cli.py", files)
        self.assertIn(PACKAGE / "blocks/point/__init__.py", files)
        for path in files:
            with self.subTest(str(path.relative_to(PACKAGE))):
                self.assertEqual(outside_imports(path.read_text(), _package(path)), [])

    def test_only_the_sheet_cutters_use_the_extra_dependencies(self) -> None:
        for path in (p for p in engine_files() if p.suffix == ".py" and p.name not in CUTTERS):
            with self.subTest(str(path.relative_to(PACKAGE))):
                found = imported(path.read_text(), _package(path))
                self.assertEqual([m for m in found if _top(m) in EXTRAS], [])

    def test_importing_the_engine_reads_no_config_and_has_no_side_effects(self) -> None:
        # Neither a missing nor a malformed configuration should prevent a plain import.
        with tempfile.TemporaryDirectory() as away:
            for config in ("missing", "malformed"):
                with self.subTest(config=config):
                    if config == "malformed":
                        (Path(away) / "reelforge.toml").write_text("not valid TOML")
                    done = subprocess.run(
                        [
                            sys.executable,
                            "-Werror::DeprecationWarning",
                            "-c",
                            "import reelforge.api, reelforge.cli_extension, reelforge.cli",
                        ],
                        cwd=away,
                        capture_output=True,
                        text=True,
                        check=False,
                        timeout=60,
                    )
                    self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))


class BoundaryCheckerTest(unittest.TestCase):
    """The boundary check notices an import that crosses it."""

    def test_an_import_of_a_project_from_the_engine_is_caught(self) -> None:
        self.assertEqual(
            outside_imports("from myproject.names import POST_NAME\n"),
            ["myproject.names.POST_NAME"],
        )
        self.assertEqual(outside_imports("import publishing.queue\n"), ["publishing.queue"])
        self.assertEqual(outside_imports("import build\n"), ["build"])

    def test_relative_and_standard_imports_stay_inside(self) -> None:
        self.assertEqual(outside_imports("from .. import Block\n", "reelforge.blocks.point"), [])
        self.assertEqual(outside_imports("from . import render\n", "reelforge"), [])
        self.assertEqual(outside_imports("import json\nfrom pathlib import Path\n"), [])
        self.assertEqual(outside_imports("from reelforge.blocks import CATALOG\n"), [])


if __name__ == "__main__":
    unittest.main()
