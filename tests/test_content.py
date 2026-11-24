"""Il post composto dai testi versionati in content/<cf>/: copy.json e facts.json, dal modello del
post (qui la scheda del brand pack di prova, o la spiegazione del motore)."""

import json
import tempfile
import unittest
from pathlib import Path

from reelforge import content

from .examples import write_post


class ComposedTest(unittest.TestCase):
    def test_the_post_comes_from_copy_and_facts_in_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            post = content.composed("00000000001", folder)
        self.assertEqual(post["name"], "Officine Lumen")
        self.assertEqual(post["hook_text"], "Lampade che si accendono da sole? Ecco come.")
        self.assertTrue(
            post["caption"].startswith("Lampade che si accendono da sole? Ecco come. 💡")
        )
        self.assertIn("\n\n🔗 lumen.example\n\n", post["caption"])

    def test_the_post_is_found_in_the_folder_of_its_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001", "approvati")
            post = content.composed("00000000001", folder)
        self.assertEqual(post["name"], "Officine Lumen")

    def test_a_copy_without_its_hook_stops_the_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            write_post(folder, "00000000001")
            copy = folder / "00000000001/copy.json"
            copy.write_text(json.dumps({"emoji": "💡", "what": "Lampade.", "slides": [{}]}))
            with self.assertRaises(SystemExit) as stop:
                content.composed("00000000001", folder)
        self.assertIn("copy.json di 00000000001 senza hook", str(stop.exception.code))


class FirstSceneTest(unittest.TestCase):
    """Quanto dura la prima scena del reel, da cui vengono la resa e la copertina della coda."""

    def test_the_first_scene_of_each_kind_of_copy(self) -> None:
        hook = "Lampade che si accendono da sole quando entri in casa? Le fanno in bottega. 💡"
        cases = [
            # Un giorno senza copy.json: la scena più corta.
            (None, 3),
            # Un copy.json senza gancio, o una spiegazione: la copertina fissa.
            ({}, 3),
            ({"format": "explainer", "hook": hook}, 3),
            # Una spiegazione che si apre con un'immagine: la sua scena.
            ({"format": "explainer", "slides": [{"kind": "immagine", "image": "m.png"}]}, 4),
            ({"format": "explainer", "slides": [{"pose": "spiega"}]}, 3),
            # Una scheda si apre con la copertina, lunga o corta che sia il gancio.
            ({"hook": hook}, 3),
        ]
        for copy, seconds in cases:
            with self.subTest(copy=copy):
                self.assertEqual(content.first_scene(copy), seconds)


if __name__ == "__main__":
    unittest.main()
