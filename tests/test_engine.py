"""Il confine del motore (#407): il pacchetto del motore (auxio_social/, tranne la pubblicazione che
resta in Auxio), i suoi blocchi (social/blocks/) e i suoi formati (social/formats/) non sanno
niente dell'Italia, delle regioni o del Registro, e non importano il codice di Auxio (auxio/).
Quello sta nel brand pack di Auxio: blocchi, modelli, geografia e regole."""

import re
import unittest
from pathlib import Path

SOCIAL = Path(__file__).resolve().parent.parent
# I moduli della pubblicazione: studio, coda, calendario, Worker, controlli e statistiche restano
# in Auxio (fase 2 del motore, #401), e possono sapere di Auxio.
PUBLICATION = {
    "bucket.py",
    "changes.py",
    "flow.md",
    "flow.py",
    "insights.py",
    "program.py",
    "promo.py",
    "published.py",
    "queue.py",
    "schedule.py",
    "studio.py",
}
# L'Italia (anche «italiana», «Italy»), le regioni (anche «regione», `region_key`) e il Registro.
AUXIO = re.compile(r"itali|italy|region|registro", re.IGNORECASE)
AUXIO_CODE = re.compile(r"^\s*(from|import) auxio\b(?!_social)", re.MULTILINE)


def engine_files() -> list[Path]:
    package = [
        path
        for path in sorted((SOCIAL / "auxio_social").iterdir())
        if path.is_file() and path.name not in PUBLICATION
    ]
    parts = [
        path
        for folder in ("blocks", "formats")
        for path in sorted((SOCIAL / folder).rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    ]
    return package + parts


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

    def test_the_engine_does_not_import_the_code_of_auxio(self) -> None:
        for path in engine_files():
            if path.suffix == ".py":
                with self.subTest(str(path.relative_to(SOCIAL))):
                    self.assertIsNone(AUXIO_CODE.search(path.read_text()))


if __name__ == "__main__":
    unittest.main()
