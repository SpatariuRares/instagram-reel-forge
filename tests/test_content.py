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


if __name__ == "__main__":
    unittest.main()
