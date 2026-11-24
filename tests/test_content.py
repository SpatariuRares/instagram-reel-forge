"""The post composed from the versioned texts in content/<cf>/: copy.json and facts.json, by the
post's model (here the card model of the test brand pack, or the engine's explainer)."""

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
        self.assertIn("copy.json of 00000000001 without hook", str(stop.exception.code))


class FirstSceneTest(unittest.TestCase):
    """How long the first scene of the reel lasts, which the render and the queue cover rely on."""

    def test_the_first_scene_of_each_kind_of_copy(self) -> None:
        hook = "Lampade che si accendono da sole quando entri in casa? Le fanno in bottega. 💡"
        cases = [
            # A day without copy.json: the shortest scene.
            (None, 3),
            # A copy.json without a hook, or an explainer: the fixed cover.
            ({}, 3),
            ({"format": "explainer", "hook": hook}, 3),
            # An explainer that opens with an image: its scene.
            ({"format": "explainer", "slides": [{"kind": "immagine", "image": "m.png"}]}, 4),
            ({"format": "explainer", "slides": [{"pose": "spiega"}]}, 3),
            # A card opens with the cover, however long or short the hook is.
            ({"hook": hook}, 3),
        ]
        for copy, seconds in cases:
            with self.subTest(copy=copy):
                self.assertEqual(content.first_scene(copy), seconds)


if __name__ == "__main__":
    unittest.main()
