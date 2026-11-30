"""The explainer, meme and promo models as they were before the news-recap model: the same
carousel slides and reel scenes, each scene as long as before, for the same copy.json."""

import json
import tempfile
import unittest
from pathlib import Path

from reelforge import compose, content, models
from tests import test_meme, test_promo

# An explainer: two points, the second a figure of the research facts.
SOURCE = test_promo.SOURCE
EXPLAINER = {
    "format": "explainer",
    "name": "Lampade",
    "hook": "Perché una lampada si accende da sola? 💡",
    "emoji": "💡",
    "reel_seconds": 40,
    "slides": [
        {
            "tag": "Il sensore",
            "title": "Sente il movimento",
            "text": "Un sensore vede il calore del corpo e accende la luce.",
            "pose": "presenta",
        },
        {
            "tag": "I numeri",
            "title": "Già in tante case",
            "value": "1.200",
            "label": "lampade vendute",
            "source": SOURCE,
            "pose": "spiega",
        },
    ],
    "caption": "Perché una lampada si accende da sola? 💡\n\nSalva il post.",
}


def plans(name: str, copy: dict, facts: dict | None, picture: str | None = None) -> tuple:
    """The carousel slides and reel scenes of `copy`, composed from a post folder `name`."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / name).mkdir()
        (folder / name / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        if facts is not None:
            (folder / name / "facts.json").write_text(json.dumps(facts, ensure_ascii=False))
        if picture:
            (folder / name / picture).write_bytes(b"\x89PNG")
        post = content.composed(name, folder)
    model = models.model_of(post)
    carousel = compose.carousel_plan(model.carousel(post))
    reel = compose.reel_plan(post, model.reel(post))
    return (
        [(slide.block, slide.slide.get("title")) for slide in carousel.slides],
        [(scene.block, scene.seconds) for scene in reel.scenes],
    )


class EngineModelsPinnedTest(unittest.TestCase):
    def test_the_explainer_is_unchanged(self) -> None:
        carousel, reel = plans("lampade", EXPLAINER, test_promo.FACTS)
        self.assertEqual(
            carousel,
            [
                ("cover", None),
                ("point", "Sente il movimento"),
                ("point", "Già in tante case"),
                ("closing", None),
            ],
        )
        self.assertEqual(reel, [("cover", 3), ("point", 4), ("point", 4), ("closing", 3)])

    def test_the_meme_is_unchanged(self) -> None:
        carousel, reel = plans("lunedi", test_meme.COPY, None, picture="meme.png")
        self.assertEqual(carousel, [("image", "Lunedì mattina")])
        self.assertEqual(reel, [("image", 4), ("closing", 3)])

    def test_the_promo_is_unchanged(self) -> None:
        carousel, reel = plans("lumen", test_promo.COPY, test_promo.FACTS)
        self.assertEqual(
            carousel,
            [
                ("cover", None),
                ("point", "La lampada che ti sente"),
                ("point", "Già in tante case"),
                ("point", "Provala a casa tua"),
                ("closing", None),
            ],
        )
        self.assertEqual(
            reel, [("cover", 3), ("point", 4), ("point", 4), ("point", 4), ("closing", 3)]
        )
