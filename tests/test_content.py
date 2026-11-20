"""Il post composto dai testi versionati in content/<cf>/: copy.json e facts.json."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_the_caption_tags_the_profile_linked_from_the_site(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            facts = folder / "00000000001/facts.json"
            known = json.loads(facts.read_text())
            known["instagram_site"] = {"handle": "lumen.lab", "url": "https://www.lumen.example/"}
            facts.write_text(json.dumps(known))
            caption = content.composed("00000000001", folder)["caption"]
            self.assertIn("🔗 lumen.example\n👋 @lumen.lab\n", caption)
            # Il profilo comunicato dalla startup vince su quello del sito.
            facts.write_text(json.dumps(known | {"instagram": "lumen"}))
            caption = content.composed("00000000001", folder)["caption"]
            self.assertIn("👋 @lumen\n", caption)

    def test_a_reported_startup_is_not_tagged_as_innovative(self) -> None:
        """Una Startup segnalata (ADR-0015) non è nel Registro: niente #startupinnovative."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            self.assertIn("#startupinnovative", content.composed("00000000001", folder)["caption"])
            facts = folder / "00000000001/facts.json"
            facts.write_text(json.dumps(json.loads(facts.read_text()) | {"reported": True}))
            caption = content.composed("00000000001", folder)["caption"]
            self.assertNotIn("#startupinnovative", caption)
            self.assertTrue(caption.endswith("#startupitaliane #lavoroinstartup #auxio"))

    def test_a_pmi_or_an_incubator_is_not_tagged_as_innovative_startup(self) -> None:
        """Una PMI innovativa o un incubatore (ADR-0016) non sono startup innovative."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            facts = folder / "00000000001/facts.json"
            known = json.loads(facts.read_text())
            for section in ("pmi", "incubator"):
                facts.write_text(json.dumps(known | {"section": section}))
                caption = content.composed("00000000001", folder)["caption"]
                self.assertNotIn("#startupinnovative", caption)

    def test_new_facts_keep_the_profile_linked_from_the_site(self) -> None:
        detail = {
            "name": "Officine Lumen",
            "municipality": "MODENA",
            "region": "EMILIA-ROMAGNA",
            "locations": [],
            "site": {"url": "https://www.lumen.example/"},
            "description": {"text": "Lampade."},
            "communicated": {"catalog": {}},
        }
        catalog = {"features": []}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            facts = folder / "00000000001/facts.json"
            site = {"handle": "lumen.lab", "url": "https://www.lumen.example/"}
            facts.write_text(json.dumps(json.loads(facts.read_text()) | {"instagram_site": site}))
            answers = {"/startups/00000000001": detail, "/startups": catalog}
            with (
                mock.patch.object(content, "CONTENT", folder),
                mock.patch.object(content, "get_json", answers.get),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                content.facts("00000000001")
            known = json.loads(facts.read_text())
        self.assertIsNone(known["instagram"])
        self.assertEqual(known["instagram_site"], site)

    def test_a_found_startup_is_written_as_outside_the_registry(self) -> None:
        """Una Startup trovata nelle notizie (#383) non è nel Registro, come una segnalata."""
        detail = {
            "name": "Viaggiamo",
            "origin": "found",
            "reported": False,
            "municipality": "MILANO",
            "region": "LOMBARDIA",
            "locations": [],
            "site": {"url": "https://www.viaggiamo.example/"},
            "description": {"text": "Viaggi di gruppo."},
            "communicated": {"catalog": {}},
        }
        answers = {"/startups/00000000001": detail, "/startups": {"features": []}}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with (
                mock.patch.object(content, "CONTENT", folder),
                mock.patch.object(content, "get_json", answers.get),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                content.facts("00000000001")
            facts = json.loads(next(folder.rglob("facts.json")).read_text())
        self.assertFalse(content.is_innovative_startup(facts))

    def test_the_post_is_found_in_the_folder_of_its_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001", "approvati")
            post = content.composed("00000000001", folder)
        self.assertEqual(post["name"], "Officine Lumen")

    def test_the_facts_of_a_new_startup_start_among_the_drafts(self) -> None:
        detail = {
            "name": "Officine Lumen",
            "municipality": "MODENA",
            "region": "EMILIA-ROMAGNA",
            "locations": [],
            "site": {"url": "https://www.lumen.example/"},
            "description": {"text": "Lampade."},
            "communicated": {"catalog": {}},
        }
        answers = {"/startups/00000000001": detail, "/startups": {"features": []}}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with (
                mock.patch.object(content, "CONTENT", folder),
                mock.patch.object(content, "get_json", answers.get),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                content.facts("00000000001")
            written = sorted(str(path.relative_to(folder)) for path in folder.rglob("*.json"))
        self.assertEqual(written, ["bozze/00000000001/facts.json"])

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

    def test_the_cover_region_comes_from_the_copy_as_written(self) -> None:
        # Una regola sola per composed e per il turno delle copertine (cover.variant_index): dal
        # copy.json com'è, gancio con le emoji; una spiegazione è senza regione.
        known = {
            "places": ["Cesena", "Milano"],
            "region": "LOMBARDIA",
            "place_regions": {"Cesena": "EMILIA-ROMAGNA", "Milano": "LOMBARDIA"},
        }
        hooked = {"hook": "Lampade che si accendono? A Milano. 💡"}
        self.assertEqual(content.cover_region(known, hooked), "LOMBARDIA")
        self.assertEqual(content.cover_region(known, {"hook": "Lampade? 💡"}), "EMILIA-ROMAGNA")
        self.assertIsNone(content.cover_region(known, hooked | {"format": "explainer"}))

    def test_three_places_read_as_a_list(self) -> None:
        self.assertEqual(content.spoken(["Cesena", "Milano", "Modena"]), "Cesena, Milano e Modena")
        self.assertEqual(content.spoken(["Cesena", "Milano"]), "Cesena e Milano")
        self.assertEqual(content.spoken(["Cesena"]), "Cesena")


if __name__ == "__main__":
    unittest.main()


class FirstSceneTest(unittest.TestCase):
    """Quanto dura la prima scena del reel, da cui vengono la resa e la copertina della coda."""

    def test_the_first_scene_of_each_kind_of_copy(self) -> None:
        hook = "Lampade che si accendono da sole quando entri in casa? Le fanno a Modena. 💡"
        cases = [
            # Un giorno senza copy.json: la scena più corta.
            (None, 3),
            # Un copy.json senza gancio, o una spiegazione: la copertina fissa.
            ({}, 3),
            ({"format": "explainer", "hook": hook}, 3),
            # Una spiegazione che si apre con un'immagine: la sua scena.
            ({"format": "explainer", "slides": [{"kind": "immagine", "image": "m.png"}]}, 4),
            ({"format": "explainer", "slides": [{"pose": "spiega"}]}, 3),
            # Il gancio di una startup, senza l'emoji: 14 parole arrivano al massimo.
            ({"hook": hook}, 4),
            ({"hook": "Lampade da sole? 💡"}, 3),
        ]
        for copy, seconds in cases:
            with self.subTest(copy=copy):
                self.assertEqual(content.first_scene(copy), seconds)
