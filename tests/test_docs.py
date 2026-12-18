"""The README documents every table of reelforge.toml and brand.toml: the module docstrings of
config.py and brand.py list them in their TOML examples, and a table added there without a word in
the README fails here, before the docs drift apart."""

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# A TOML table header in a docstring example: `[checks]`, `[layouts.point]`, `[[assets.required]]`.
HEADER = re.compile(r"^\s*\[\[?([\w.]+)\]\]?", re.MULTILINE)


def tables(module: str) -> set[str]:
    """The top-level tables the docstring of `module` shows in its TOML example."""
    doc = ast.get_docstring(ast.parse((ROOT / module).read_text())) or ""
    return {header.split(".")[0] for header in HEADER.findall(doc)}


class ReadmeTablesTest(unittest.TestCase):
    def test_every_documented_table_is_in_the_readme(self) -> None:
        readme = (ROOT / "README.md").read_text()
        for module in ("src/reelforge/config.py", "src/reelforge/brand.py"):
            found = tables(module)
            self.assertTrue(found, module)
            for table in sorted(found):
                with self.subTest(module=module, table=table):
                    self.assertRegex(readme, rf"\[\[?{re.escape(table)}[\].]")
