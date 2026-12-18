"""The explainer model (models/explainer.py) owns its rules: its fields, how it composes, the
problems of its slides and the length of its reel. The rules are checked through Model.compose
and `reelforge check`, with the same messages as before."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from reelforge import rules
from reelforge.blocks import point
from reelforge.models import EXPLAINER_MODEL, explainer
from reelforge.models.model import Model, explained, with_slides

from .examples import FACTS, FIGURE, run_cli

ROOT = Path(__file__).resolve().parent.parent
CAPTION = "Le stock option, spiegate.\n\nLe fonti sono nel post."


def explainer_copy(slides: list[dict], reel_seconds: int = 40) -> dict:
    """The copy.json of an explainer with `slides`."""
    return {
        "format": "explainer",
        "name": "Le stock option",
        "hook": "Cosa sono le stock option? Te lo spiego. 📈",
        "emoji": "📈",
        "slides": slides,
        "caption": CAPTION,
        "reel_seconds": reel_seconds,
    }


def write_explainer(folder: Path, copy: dict, facts: list[dict]) -> None:
    """The post folder of an explainer: copy.json, facts.json with the research, and the
    illustrations its slides name, so that only the rules of the slides can fail."""
    folder.mkdir(parents=True)
    (folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
    (folder / "facts.json").write_text(json.dumps({"research": facts}, ensure_ascii=False))
    for slide in copy["slides"]:
        if isinstance(slide.get("image"), str):
            (folder / slide["image"]).write_bytes(b"")


def problems(slides: list[dict], facts: list[dict], reel_seconds: int) -> list[str]:
    """The problems the explainer model stops with when composing `slides` (none: it composes)."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "post" / "stock-option"
        copy = explainer_copy(slides, reel_seconds)
        write_explainer(folder, copy, facts)
        try:
            EXPLAINER_MODEL.compose("stock-option", folder, copy)
        except SystemExit as stop:
            header, *lines = str(stop.code).splitlines()
            assert header == "the slides of Le stock option do not work:", header
            return lines
    return []


class ExplainerProblemsTest(unittest.TestCase):
    def test_a_figure_from_the_research_passes(self) -> None:
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        self.assertEqual(problems([FIGURE, text], FACTS, 40), [])

    def test_two_facts_from_the_same_page_both_count(self) -> None:
        # Two facts on the same URL: the figure of the first is not lost behind the second.
        later = {"url": FACTS[0]["url"], "fact": "Un altro fatto della stessa pagina."}
        self.assertEqual(problems([FIGURE], [*FACTS, later], 40), [])

    def test_each_rule_names_its_slide(self) -> None:
        slides = [
            dict(FIGURE, value="1.300"),
            dict(FIGURE, source="https://altro.example/"),
            {"tag": "Novità 2025", "title": "Dal 2025", "text": "Cambia.", "pose": "spiega"},
            {"tag": "Due", "title": "Due contenuti", "text": "Uno.", "items": [], "pose": "ciao"},
            {"tag": "Lunga", "title": "Troppe parole", "text": "parola " * 60, "pose": "pensa"},
            {"tag": "Lunga", "title": "Di nuovo", "text": "Breve.", "pose": "pensa"},
        ]
        self.assertEqual(
            problems(slides, FACTS, 40),
            [
                "slide 1 (Quante sono): 1.300 is not in the research facts",
                "slide 2 (Quante sono): the source is not among the research facts in facts.json",
                "slide 3 (Dal 2025): 2025, 2025 is not in the research facts",
                "slide 4 (Due contenuti): a single content among text, items, value and image "
                "missing",
                "slide 5 (Troppe parole): in the reel it cannot be read in 9 seconds",
                "slide 6 (Di nuovo): the same pose as the slide before",
            ],
        )

    def test_an_expression_is_a_pose_like_the_others(self) -> None:
        def text(pose: str, title: str) -> dict:
            return {"tag": "Cos'è", "title": title, "text": "Una legge.", "pose": pose}

        self.assertEqual(
            problems(
                [text("sorpresa", "Uno"), text("spiega", "Due"), text("sorpresa", "Tre")], FACTS, 40
            ),
            [],
        )
        self.assertEqual(
            problems(
                [text("sorpresa", "Uno"), text("sorpresa", "Due"), text("salta", "Tre")], FACTS, 40
            ),
            [
                "slide 2 (Due): the same pose as the slide before",
                "slide 3 (Tre): «salta» is neither a pose nor an expression",
            ],
        )

    def test_an_illustration_is_a_content_like_the_others(self) -> None:
        drawing = {"tag": "Il taglio", "title": "A pezzi", "image": "forbici.png", "pose": "pensa"}
        captioned = dict(drawing, caption="La bandiera tagliata a strisce", pose="spiega")
        self.assertEqual(problems([drawing, captioned], FACTS, 40), [])
        self.assertEqual(
            problems(
                [
                    dict(drawing, image="../segreti.png", title="Fuori"),
                    dict(drawing, image="forbici.gif", title="Formato", pose="spiega"),
                    dict(drawing, caption="parola " * 13, title="Lunga"),
                    dict(drawing, text="E un testo.", title="Due", pose="spiega"),
                    dict(drawing, caption="Ne restano 1.300", title="Cifra"),
                ],
                FACTS,
                40,
            ),
            [
                "slide 1 (Fuori): «image» is the name of a file in the post folder",
                "slide 2 (Formato): «image» is a PNG, a JPEG or a WebP",
                "slide 3 (Lunga): «caption» over 12 words",
                "slide 4 (Due): a single content among text, items, value and image missing",
                "slide 5 (Cifra): 1.300 is not in the research facts",
            ],
        )

    def test_a_slide_shows_the_presenter_once(self) -> None:
        meme = {"tag": "In breve", "title": "Il piano", "image": "meme.png", "pose": "pensa"}
        alone = {"tag": "In breve", "title": "Il piano", "image": "meme.png", "presenter": False}
        self.assertEqual(
            problems(
                [
                    dict(meme, image_has_presenter=True),
                    dict(alone, image_has_presenter=True, title="Da sola"),
                    dict(alone, title="Senza posa"),
                    dict(meme, title="Lato", side="sopra", pose="spiega"),
                    dict(meme, title="Sì o no", presenter="no", pose="indica"),
                    {
                        "tag": "Cos'è",
                        "title": "Testo",
                        "text": "Una legge.",
                        "image_has_presenter": True,
                    },
                ],
                FACTS,
                60,
            ),
            [
                "slide 1 (Il piano): the presenter is already in the image and a slide shows her "
                'only once: write "presenter": false',
                "slide 4 (Lato): «side» is destra or sinistra",
                "slide 5 (Sì o no): «presenter» is true or false",
                "slide 6 (Testo): pose missing",
            ],
        )
        self.assertEqual(
            point.presenter_problems(
                {"text": "Una legge.", "image_has_presenter": True}, "slide 1"
            ),
            ["slide 1: «image_has_presenter» only works with «image»"],
        )

    def test_an_image_slide_is_only_its_picture_and_its_title(self) -> None:
        meme = {"kind": "image", "image": "meme.png", "title": "EU Inc, il piano"}
        self.assertEqual(problems([dict(meme, image_has_presenter=True), FIGURE], FACTS, 40), [])
        self.assertEqual(
            problems(
                [
                    dict(meme, title="Un titolo troppo lungo per davvero"),
                    dict(meme, title="Lunghissimissimissimo"),
                    dict(meme, title="Senza posa", pose="pensa", text="E un testo."),
                    dict(meme, title="Fuori", image="../meme.png"),
                    dict(meme, title="Nel 2025"),
                    {"kind": "image", "title": "Vuota"},
                    dict(meme, kind="meme", title="Meme"),
                ],
                FACTS,
                60,
            ),
            [
                "slide 1 (Un titolo troppo lungo per davvero): «title» over 5 words",
                "slide 1 (Un titolo troppo lungo per davvero): «title» over 20 characters, "
                "it does not fit a line",
                "slide 2 (Lunghissimissimissimo): «title» over 20 characters, it does not fit a "
                "line",
                "slide 3 (Senza posa): «image» shows only the image and the title, without "
                "pose, text",
                "slide 4 (Fuori): «image» is the name of a file in the post folder",
                "slide 5 (Nel 2025): 2025 is not in the research facts",
                "slide 6 (Vuota): image missing",
                "slide 7 (Meme): unknown kind «meme», they are point, image, scene3d",
            ],
        )

    def test_an_old_italian_kind_says_its_new_name(self) -> None:
        old = dict(FIGURE, kind="punto")
        [problem] = problems([old], FACTS, 40)
        self.assertIn("unknown kind «punto»: «punto» is now «point»", problem)

    def test_the_caption_of_an_illustration_takes_reading_time(self) -> None:
        drawing = {"tag": "Il taglio", "title": "A pezzi", "image": "forbici.png", "pose": "pensa"}
        # One second to enter, then 6 words a second: title and caption, 2 + 28 words.
        self.assertEqual(point.reading_seconds(dict(drawing, caption="parola " * 28)), 6)

    def test_the_reel_stays_within_the_chosen_length(self) -> None:
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        slides = [FIGURE, text, dict(FIGURE, pose="pensa")]
        # Cover 3, three scenes of 4 (the minimum), closing 3: 18 seconds.
        # The explainer declares its reel length; the shared rules module no longer pins it.
        self.assertEqual(explainer.reel_seconds(slides), 18)
        self.assertFalse(hasattr(rules, "reel_seconds"))
        self.assertEqual(problems(slides, FACTS, 18), [])
        self.assertEqual(
            problems(slides, FACTS, 15),
            [
                "the reel lasts 18 seconds, more than the 15 of reel_seconds: "
                "shorten the texts or remove a slide"
            ],
        )


class ComposeTest(unittest.TestCase):
    def test_an_explainer_composes_with_its_research_and_hook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "stock-option"
            copy = explainer_copy([FIGURE])
            write_explainer(folder, copy, FACTS)
            post = EXPLAINER_MODEL.compose("stock-option", folder, copy)
        self.assertEqual(post["research"], FACTS)
        self.assertEqual(post["hook_text"], "Cosa sono le stock option? Te lo spiego.")
        self.assertEqual(post["images"], [])

    def test_a_copy_without_its_fields_names_them(self) -> None:
        copy = explainer_copy([FIGURE])
        del copy["slides"], copy["reel_seconds"]
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit) as stop:
            EXPLAINER_MODEL.compose("stock-option", Path(tmp), copy)
        self.assertEqual(
            stop.exception.code, "copy.json of stock-option without slides, reel_seconds"
        )

    def test_a_post_without_a_reel_has_no_reel_seconds_nor_its_length(self) -> None:
        # A carousel-only post: reel_seconds is neither required nor checked, even if present.
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        slides = [FIGURE, text, dict(FIGURE, pose="pensa")]
        for reel_seconds in (None, 5):
            with self.subTest(reel_seconds=reel_seconds), tempfile.TemporaryDirectory() as tmp:
                copy = explainer_copy(slides) | {"formats": ["carousel"]}
                if reel_seconds is None:
                    del copy["reel_seconds"]
                else:
                    copy["reel_seconds"] = reel_seconds
                folder = Path(tmp) / "stock-option"
                write_explainer(folder, copy, FACTS)
                post = EXPLAINER_MODEL.compose("stock-option", folder, copy)
                self.assertEqual(post["slides"], slides)
                # A brand pack model that passes its reel_seconds to with_slides: not checked.
                if reel_seconds is not None:
                    post = with_slides(EXPLAINER_MODEL, folder, copy, slides, reel_seconds)
                    self.assertEqual(post["slides"], slides)

    def test_a_post_with_a_reel_still_needs_reel_seconds_and_keeps_its_length(self) -> None:
        copy = explainer_copy([FIGURE]) | {"formats": ["carousel", "reel"]}
        del copy["reel_seconds"]
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit) as stop:
            EXPLAINER_MODEL.compose("stock-option", Path(tmp), copy)
        self.assertEqual(stop.exception.code, "copy.json of stock-option without reel_seconds")

    def test_the_reel_length_is_the_one_of_the_model_that_composes(self) -> None:
        # A model built like the explainer declares its own reel: its length, not the
        # explainer's, is checked against reel_seconds.
        twice = Model(
            name="twice",
            carousel=explained,
            reel=lambda post: explained(post) * 2,
            compose=lambda *a: {},
            kinds=EXPLAINER_MODEL.kinds,
        )
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        copy = explainer_copy([FIGURE, text, dict(FIGURE, pose="pensa")], 18)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "stock-option"
            write_explainer(folder, copy, FACTS)
            self.assertEqual(
                with_slides(EXPLAINER_MODEL, folder, copy, copy["slides"], 18)["images"], []
            )
            with self.assertRaises(SystemExit) as stop:
                with_slides(twice, folder, copy, copy["slides"], 18)
        self.assertEqual(
            stop.exception.code,
            "the slides of Le stock option do not work:\n"
            "the reel lasts 36 seconds, more than the 18 of reel_seconds: "
            "shorten the texts or remove a slide",
        )


class CheckTest(unittest.TestCase):
    """`reelforge check` on an explainer post gives the rules of the model."""

    def check(self, copy: dict) -> tuple[str, object]:
        with tempfile.TemporaryDirectory() as tmp:
            write_explainer(Path(tmp) / "stock-option", copy, FACTS)
            return run_cli("check", "stock-option", f"--content={tmp}")

    def test_the_rules_hold(self) -> None:
        self.assertEqual(
            self.check(explainer_copy([FIGURE])), ("stock-option: the rules hold\n", 0)
        )

    def test_a_reel_too_long_stops_with_its_length(self) -> None:
        text = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
        printed, code = self.check(explainer_copy([FIGURE, text, dict(FIGURE, pose="pensa")], 15))
        self.assertEqual(printed, "")
        self.assertEqual(
            code,
            "the slides of Le stock option do not work:\n"
            "the reel lasts 18 seconds, more than the 15 of reel_seconds: "
            "shorten the texts or remove a slide",
        )


class FreshInterpreterTest(unittest.TestCase):
    def test_the_explainer_module_imports_and_composes_on_its_own(self) -> None:
        # In a fresh interpreter the explainer module is the first import, with its fields, its
        # problems and its reel length: no hidden import order, and importing it does not reach
        # the shared content module.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "stock-option"
            copy = explainer_copy([FIGURE])
            write_explainer(folder, copy, FACTS)
            code = (
                "import json, sys\n"
                "from pathlib import Path\n"
                "from reelforge.models.explainer import FIELDS, MODEL, problems, reel_seconds\n"
                "print('reelforge.content' in sys.modules)\n"
                f"folder = Path({str(folder)!r})\n"
                "copy = json.loads((folder / 'copy.json').read_text())\n"
                "print(MODEL.compose('stock-option', folder, copy)['hook_text'])\n"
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
            done.stdout.splitlines(), ["False", "Cosa sono le stock option? Te lo spiego."]
        )


if __name__ == "__main__":
    unittest.main()
