"""Il post composto dai testi versionati in content/<cf>/: copy.json e facts.json."""

import json
import tempfile
import unittest
from pathlib import Path

from auxio_social import content

from .examples import write_post


class ComposedTest(unittest.TestCase):
    def test_the_post_comes_from_copy_and_facts_in_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            post = content.composed("00000000001", folder)
        self.assertEqual(post["name"], "Officine Lumen")
        self.assertEqual(post["site"], "lumen.example")
        self.assertEqual(post["hook_place"], "Modena")
        self.assertTrue(post["caption"].startswith("Lampade che si accendono da sole? Modena. 💡"))
        self.assertIn("📍 Modena\n🔗 lumen.example", post["caption"])

    def test_a_copy_without_its_hook_stops_the_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            copy = folder / "00000000001/copy.json"
            copy.write_text(json.dumps({"emoji": "💡", "what": "Lampade."}))
            with self.assertRaises(SystemExit) as stop:
                content.composed("00000000001", folder)
        self.assertIn("copy.json di 00000000001 senza hook", str(stop.exception.code))

    def test_the_strong_fact_is_words_of_what(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            self.assertEqual(content.composed("00000000001", folder)["what_key"], "")
            copy = folder / "00000000001/copy.json"
            written = json.loads(copy.read_text())
            copy.write_text(json.dumps(written | {"what_key": "da sole"}, ensure_ascii=False))
            with self.assertRaises(SystemExit) as stop:
                content.composed("00000000001", folder)
        self.assertIn("what_key «da sole» non è in what", str(stop.exception.code))

    def test_each_office_shows_its_own_region(self) -> None:
        # Sedi a Cesena e a Milano, sede legale in Lombardia: il gancio nomina Cesena.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            facts = folder / "00000000001/facts.json"
            known = json.loads(facts.read_text())
            known |= {
                "places": ["Cesena", "Milano"],
                "region": "LOMBARDIA",
                "place_regions": {"Cesena": "EMILIA-ROMAGNA", "Milano": "LOMBARDIA"},
            }
            facts.write_text(json.dumps(known))
            copy = folder / "00000000001/copy.json"
            written = json.loads(copy.read_text())
            copy.write_text(
                json.dumps(written | {"hook": "Lampade che si accendono? A Cesena. 💡"})
            )
            post = content.composed("00000000001", folder)
        self.assertEqual(post["place"], "Cesena e Milano")
        self.assertEqual(post["region"], "Emilia-Romagna e Lombardia")
        # La sagoma della copertina è la regione della città del gancio.
        self.assertEqual(post["region_key"], "EMILIA-ROMAGNA")


if __name__ == "__main__":
    unittest.main()
