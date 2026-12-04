"""The engine promo model of the promotional page: a post with an offer, a proof and a call to
action, composed from copy.json and facts.json and turned into its Scene Plans, like the
explainer."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from reelforge import compose, content, models

ROOT = Path(__file__).resolve().parent.parent

SOURCE = "https://www.lumen.example/prove"
FACTS = {"research": [{"url": SOURCE, "fact": "1.200 lampade vendute nel 2025"}]}
# A promotional post: the hook, then the offer, the proof (a figure of the research facts) and
# the call to action, each one point of the explainer, with the caption asking for the action.
COPY = {
    "format": "promo",
    "name": "Lampada Lumen",
    "hook": "Una lampada che si accende da sola? Eccola. 💡",
    "emoji": "💡",
    "reel_seconds": 40,
    "offer": {
        "tag": "L'offerta",
        "title": "La lampada che ti sente",
        "text": "Si accende quando entri e si spegne quando esci.",
        "pose": "presenta",
    },
    "proof": {
        "tag": "La prova",
        "title": "Già in tante case",
        "value": "1.200",
        "label": "lampade vendute",
        "source": SOURCE,
        "pose": "spiega",
    },
    "cta": {
        "tag": "Tocca a te",
        "title": "Provala a casa tua",
        "text": "Il link è nel profilo.",
        "pose": "indica",
    },
    "caption": "Una lampada che si accende da sola? Eccola. 💡\n\nApri il link nel profilo.",
}


def composed(copy: dict) -> dict:
    """The post of `copy` with FACTS, composed by its model from a post folder."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "lumen").mkdir()
        (folder / "lumen/copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        (folder / "lumen/facts.json").write_text(json.dumps(FACTS, ensure_ascii=False))
        return content.composed("lumen", folder)


class PromoTest(unittest.TestCase):
    def stop(self, copy: dict) -> str:
        """The message the composition of `copy` stops with."""
        with self.assertRaises(SystemExit) as end:
            composed(copy)
        return str(end.exception.code)

    def test_a_promotional_post_goes_through_the_promo_model_to_its_scene_plans(self) -> None:
        post = composed(COPY)
        model = models.model_of(post)
        self.assertEqual(model.name, "promo")
        self.assertEqual(post["hook_text"], "Una lampada che si accende da sola? Eccola.")
        reel = compose.reel_plan(post, model.reel(post))
        # The cover, the offer, the proof and the call to action, then the closing block of the
        # test brand pack.
        self.assertEqual(
            [scene.block for scene in reel.scenes],
            ["cover", "point", "point", "point", "closing"],
        )
        self.assertEqual(
            [scene.slide.get("title") for scene in reel.scenes[1:4]],
            ["La lampada che ti sente", "Già in tante case", "Provala a casa tua"],
        )
        self.assertEqual(reel.seconds, sum(scene.seconds for scene in reel.scenes))
        carousel = compose.carousel_plan(model.carousel(post))
        self.assertEqual(
            [(slide.block, slide.number) for slide in carousel.slides],
            [("cover", 1), ("point", 2), ("point", 3), ("point", 4), ("closing", 5)],
        )
        self.assertEqual(carousel.slides[3].slide["title"], "Provala a casa tua")

    def test_a_promotional_post_without_its_call_to_action_stops(self) -> None:
        copy = {key: value for key, value in COPY.items() if key != "cta"}
        self.assertEqual(self.stop(copy), "copy.json of lumen without cta")

    def test_a_proof_whose_figure_is_not_in_the_research_facts_stops(self) -> None:
        proof = dict(COPY["proof"], source="https://altrove.example/")
        message = self.stop(dict(COPY, proof=proof))
        self.assertIn("the source is not among the research facts in facts.json", message)

    def test_the_first_scene_of_a_promotional_post_is_the_cover(self) -> None:
        self.assertEqual(content.first_scene({"format": "promo", "hook": COPY["hook"]}), 3)


class FreshInterpreterTest(unittest.TestCase):
    def test_the_promo_module_imports_and_composes_on_its_own(self) -> None:
        # In a fresh interpreter the promo module is the first import, with its own rules:
        # no hidden import order, and importing it does not reach the shared content module.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "lumen").mkdir()
            (folder / "lumen/copy.json").write_text(json.dumps(COPY, ensure_ascii=False))
            (folder / "lumen/facts.json").write_text(json.dumps(FACTS, ensure_ascii=False))
            code = (
                "import json, sys\n"
                "from pathlib import Path\n"
                "from reelforge.models.promo import FIELDS, MODEL\n"
                f"folder = Path({str(folder)!r})\n"
                "copy = json.loads((folder / 'lumen/copy.json').read_text())\n"
                "print('reelforge.content' in sys.modules)\n"
                "post = MODEL.compose('lumen', folder / 'lumen', copy)\n"
                "print(post['hook_text'])\n"
            )
            done = subprocess.run(
                [sys.executable, "-P", "-c", code],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            done.stdout.splitlines(), ["False", "Una lampada che si accende da sola? Eccola."]
        )


if __name__ == "__main__":
    unittest.main()
