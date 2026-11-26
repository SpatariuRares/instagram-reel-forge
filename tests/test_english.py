"""The engine speaks English: no comment or docstring in Italian comes back into src/.

The check is a heuristic on frequent Italian function words that English does not use (articles,
prepositions, «che», «è», «perché», …). It reads the comments and the docstrings of the Python
modules and the comments of the HTML, CSS and JS parts, and fails on a line with two or more of
those words, once the quoted names («…», `…`) are removed: a single quoted Italian name of a block
(`punto`), of a theme («chiaro») or a sample text is data, not a comment. Strings in the code (the
fixed texts of the content language in language.py, the sample texts of the fragments) are not
read: they are content, not documentation."""

import ast
import io
import re
import tokenize
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "reelforge"
# Frequent Italian words that are not English words, in lowercase.
ITALIAN = set(
    """
    il lo la le gli della delle degli dei dello nel nella nelle nei sulla sulle alla alle dalla
    che non una sono è anche quando perché questo questa quello quella dove senza ogni dopo
    sopra sotto già più cosa ancora tutti tutte solo poi
    """.split()
)
WORD = re.compile(r"[a-zàèéìòù]+")
QUOTED = re.compile(r"«[^»]*»|`[^`]*`|\"[^\"]*\"")
COMMENTS = re.compile(r"<!--.*?-->|/\*.*?\*/|^[ \t]*//[^\n]*$", re.DOTALL | re.MULTILINE)
# Two Italian words on a line is a sentence, not a quoted name.
THRESHOLD = 2


def italian_lines(text: str) -> list[str]:
    """The lines of `text` (a comment or a docstring) that read as Italian."""
    found = []
    for line in text.splitlines():
        words = set(WORD.findall(QUOTED.sub(" ", line).lower()))
        if len(words & ITALIAN) >= THRESHOLD:
            found.append(line.strip())
    return found


def python_documentation(source: str) -> list[str]:
    """The comments and the docstrings of a Python module."""
    texts = [
        token.string
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT
    ]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            docstring = ast.get_docstring(node, clean=False)
            if docstring:
                texts.append(docstring)
    return texts


def documentation(path: Path) -> list[str]:
    """The comments (and docstrings) of an engine file, by its kind."""
    source = path.read_text()
    if path.suffix == ".py":
        return python_documentation(source)
    return COMMENTS.findall(source)


class EnglishTest(unittest.TestCase):
    def test_the_engine_has_no_italian_comment_or_docstring(self) -> None:
        files = sorted(
            path
            for path in PACKAGE.rglob("*")
            if path.suffix in (".py", ".html", ".css", ".js") and "__pycache__" not in path.parts
        )
        self.assertIn(PACKAGE / "cli.py", files)
        self.assertIn(PACKAGE / "formats/reel/hyperframes/index.html", files)
        for path in files:
            for text in documentation(path):
                for line in italian_lines(text):
                    with self.subTest(f"{path.relative_to(PACKAGE)}"):
                        self.fail(line)


class CheckTest(unittest.TestCase):
    """The heuristic catches an Italian sentence and lets English with Italian names through."""

    def test_an_italian_comment_is_caught(self) -> None:
        source = '"""Il motore dei contenuti."""\n# La copertina è sempre la prima.\nX = 1\n'
        found = [line for text in python_documentation(source) for line in italian_lines(text)]
        self.assertCountEqual(
            found, ["Il motore dei contenuti.", "# La copertina è sempre la prima."]
        )
        comment = "<!-- Una slide al secondo, dopo il marchio -->"
        self.assertEqual(italian_lines(comment), [comment])

    def test_english_with_quoted_italian_names_passes(self) -> None:
        self.assertEqual(italian_lines("The «spiegazione» model, the `punto` block."), [])
        self.assertEqual(italian_lines('The default tag «Chi è» and «Lo sapevi?» in "it".'), [])
        self.assertEqual(italian_lines("The fixed texts of the content language."), [])

    def test_strings_in_the_code_are_not_read(self) -> None:
        source = 'TEXT = "Il nome della startup e cosa fa"\n'
        self.assertEqual(python_documentation(source), [])


if __name__ == "__main__":
    unittest.main()
