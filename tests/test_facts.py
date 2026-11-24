"""I fatti di un post dalla fonte del suo tipo (#404): il motore lancia il comando dichiarato in
reelforge.toml con l'identificativo del post, controlla il nucleo dei fatti e scrive facts.json; se
il comando fallisce, il JSON è rotto o manca un campo del nucleo si ferma e non scrive niente.

La fonte è finta: uno script Python nel progetto temporaneo, lanciato dalla sua radice."""

import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from auxio_social.config import load
from auxio_social.facts import FactsError, write

SOCIAL = Path(__file__).resolve().parent.parent

CONFIG = """\
[folders]
content = "testi"
renders = "rese"
examples = "prove"
brand = "brand"

[states]
drafts = "da-rivedere"
approved = "pronti"
published = "usciti"

[page]
type = "educational"
formats = ["reel"]

[post_types.azienda]
model = "startup"
facts_command = [{python}, "fonte.py"]

[post_types.tema]
model = "spiegazione"
"""

# I fatti che la fonte finta scrive, col nome che dice l'identificativo ricevuto.
GOOD = """\
import json, sys
print(json.dumps({
    "name": f"Azienda {sys.argv[1]}",
    "site": "https://www.azienda.example/",
    "photos": ["https://media.example/1.webp"],
    "instagram": "azienda",
    "research": [],
    "region": "EMILIA-ROMAGNA",
}))
"""


def files(folder: Path) -> set[Path]:
    return {path.relative_to(folder) for path in folder.rglob("*") if path.is_file()}


class FactsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        (self.root / "reelforge.toml").write_text(CONFIG.format(python=json.dumps(sys.executable)))
        self.content = self.root / "testi"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def source(self, code: str) -> None:
        (self.root / "fonte.py").write_text(textwrap.dedent(code))

    def write(self, post_type: str, post_id: str, fields: dict | None = None) -> Path:
        return write(load(self.root), post_type, post_id, fields or {})

    def refused(self, post_type: str, post_id: str, fields: dict | None = None) -> str:
        """Il messaggio della fermata; intanto controlla che non sia stato scritto niente."""
        before = files(self.root)
        with self.assertRaises(FactsError) as error:
            self.write(post_type, post_id, fields)
        self.assertEqual(files(self.root), before)
        return str(error.exception)

    def test_the_facts_of_the_source_make_a_new_post_among_the_drafts(self) -> None:
        self.source(GOOD)
        written = self.write("azienda", "01234567890")
        self.assertEqual(written, self.content / "da-rivedere" / "01234567890" / "facts.json")
        self.assertEqual(
            json.loads(written.read_text()),
            {
                "name": "Azienda 01234567890",
                "site": "https://www.azienda.example/",
                "photos": ["https://media.example/1.webp"],
                "instagram": "azienda",
                "research": [],
                "region": "EMILIA-ROMAGNA",
            },
        )

    def test_a_post_is_rewritten_in_its_state_keeping_its_research_and_profile(self) -> None:
        self.source(GOOD)
        folder = self.content / "pronti" / "lumen"
        folder.mkdir(parents=True)
        research = [{"fact": "Premio 2025", "url": "https://news.example/premio"}]
        profile = {"handle": "lumen.lab", "url": "https://www.lumen.example/contatti"}
        previous = {"name": "Vecchio", "research": research, "instagram_site": profile}
        (folder / "facts.json").write_text(json.dumps(previous))
        written = self.write("azienda", "lumen")
        self.assertEqual(written, folder / "facts.json")
        known = json.loads(written.read_text())
        self.assertEqual(known["name"], "Azienda lumen")
        self.assertEqual(known["research"], research)
        self.assertEqual(known["instagram_site"], profile)
        self.assertFalse((self.content / "da-rivedere").exists())

    def test_without_a_source_the_post_starts_with_empty_facts_and_its_research(self) -> None:
        written = self.write("tema", "cos-e-una-startup")
        self.assertEqual(json.loads(written.read_text()), {"research": []})
        research = [{"fact": "Sono 1.200", "url": "https://www.registro.example/dati"}]
        written.write_text(json.dumps({"research": research}))
        self.assertEqual(
            json.loads(self.write("tema", "cos-e-una-startup").read_text()),
            {"research": research},
        )

    def test_incomplete_facts_stop_naming_the_field_and_write_nothing(self) -> None:
        cases = {
            "name": {"research": []},
            "research": {"name": "Lumen"},
            "research[0].url": {"name": "Lumen", "research": [{"fact": "Premio"}]},
            "site": {"name": "Lumen", "research": [], "site": 3},
            "photos": {"name": "Lumen", "research": [], "photos": "una.webp"},
            "instagram": {"name": "Lumen", "research": [], "instagram": ["lumen"]},
            "instagram_site.handle": {
                "name": "Lumen",
                "research": [],
                "instagram_site": {"url": "https://lumen.example/"},
            },
        }
        for field, facts in cases.items():
            with self.subTest(field=field):
                self.source(f"import json\nprint(json.dumps({facts!r}))\n")
                message = self.refused("azienda", "lumen")
                self.assertIn(field, message)
                self.assertIn("azienda", message)

    def test_the_fields_declared_by_the_brand_pack_are_checked_and_written(self) -> None:
        # I campi in più dei fatti che leggono i blocchi e i modelli del brand pack (#407), col
        # loro tipo ([facts] di brand.toml); quelli che il brand pack non dichiara passano.
        fields = {
            "places": "strings",
            "region": "string",
            "place_regions": "mapping",
            "points": "points",
            "reported": "boolean",
        }
        good = {
            "name": "Lumen",
            "research": [],
            "places": ["Modena"],
            "region": None,
            "place_regions": {"Modena": "EMILIA-ROMAGNA", "Carpi": None},
            "points": [[10.9, 44.6], [11, 44]],
            "reported": False,
            "what": "Lampade.",
        }
        self.source(f"import json\nprint(json.dumps({good!r}))\n")
        written = self.write("azienda", "lumen", fields)
        self.assertEqual(json.loads(written.read_text()), good)
        wrong = {
            "places": "Modena",
            "region": 3,
            "place_regions": {"Modena": 3},
            "points": [[10.9]],
            "reported": "no",
        }
        for field, value in wrong.items():
            with self.subTest(field=field):
                facts = dict(good, **{field: value})
                self.source(f"import json\nprint(json.dumps({facts!r}))\n")
                message = self.refused("azienda", "lumen", fields)
                self.assertIn(field, message)
                self.assertIn("brand pack", message)

    def test_broken_json_stops_and_writes_nothing(self) -> None:
        for output in ('{"name": "Lumen",', '["Lumen"]'):
            with self.subTest(output=output):
                self.source(f"print({output!r})\n")
                self.assertIn("JSON", self.refused("azienda", "lumen"))

    def test_a_failing_command_stops_with_its_message_and_writes_nothing(self) -> None:
        self.source("import sys\nsys.exit('lumen: senza sito mostrato la startup non va bene')\n")
        message = self.refused("azienda", "lumen")
        self.assertIn("senza sito mostrato la startup non va bene", message)
        self.assertIn("fonte.py", message)

    def test_a_missing_command_stops_and_writes_nothing(self) -> None:
        self.assertIn("fonte.py", self.refused("azienda", "lumen"))
        config = (self.root / "reelforge.toml").read_text()
        (self.root / "reelforge.toml").write_text(
            config.replace(json.dumps(sys.executable), '"comando-che-non-esiste"')
        )
        self.assertIn("comando-che-non-esiste", self.refused("azienda", "lumen"))

    def test_an_id_unsafe_as_a_folder_name_is_refused_before_running_the_source(self) -> None:
        self.source("open('lanciata', 'w')\n" + GOOD)
        for post_id in ("", ".", "..", "../fuori", "a/b", "a\\b", "-x", ".nascosta", "a b"):
            with self.subTest(post_id=post_id):
                self.assertIn("nome di cartella", self.refused("azienda", post_id))
        # Il codice fiscale non è una regola del motore: uno slug qualsiasi va.
        self.write("azienda", "Officine_Lumen.2")

    def test_an_undeclared_post_type_names_the_declared_ones(self) -> None:
        message = self.refused("evento", "lumen")
        self.assertIn("evento", message)
        self.assertIn("azienda, tema", message)


class CommandTest(unittest.TestCase):
    """`build.py facts <tipo> <id>` lanciato dal progetto temporaneo."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        # Il brand pack di Auxio: build.py carica i blocchi, che lo leggono all'avvio.
        brand = json.dumps(str(SOCIAL / "assets" / "brand"))
        (self.root / "reelforge.toml").write_text(
            CONFIG.format(python=json.dumps(sys.executable)).replace('"brand"', brand)
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def build(self, *argv: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SOCIAL / "build.py"), *argv],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def test_the_facts_are_written_and_their_file_printed(self) -> None:
        (self.root / "fonte.py").write_text(GOOD)
        done = self.build("facts", "azienda", "lumen")
        self.assertEqual(done.returncode, 0, done.stderr)
        written = self.root / "testi" / "da-rivedere" / "lumen" / "facts.json"
        self.assertEqual(done.stdout.strip(), str(written))
        self.assertEqual(json.loads(written.read_text())["name"], "Azienda lumen")

    def test_a_failing_source_stops_the_command_with_one_line_and_no_file(self) -> None:
        (self.root / "fonte.py").write_text("import sys\nsys.exit('lumen: niente sito')\n")
        before = files(self.root)
        done = self.build("facts", "azienda", "lumen")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("lumen: niente sito", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(files(self.root), before)
