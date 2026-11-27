"""Outbound Handoff contract (`handoff.json`, `handoff_version: 1`) written by `render`."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import brand, brand_texts, compose, models, render, renderer
from reelforge.loudness import Loudness

from .examples import run_cli, work_in, write_post

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_BRAND = ROOT / "tests" / "fixture" / "brand"


class FakeRenderer:
    """Fake Renderer creating `reel.mp4` and `shot-N.jpg` slides without external binaries."""

    name = "fake"

    def carousel(self, project: Path, post: dict, plan: compose.CarouselPlan) -> None:
        pass

    def reel(self, project: Path, post: dict, plan: compose.ReelPlan) -> None:
        pass

    def check(self, project: Path, label: str) -> None:
        pass

    def video(self, project: Path, target: Path) -> None:
        target.write_bytes(b"fake-mp4")

    def slides(self, project: Path, plan: compose.CarouselPlan) -> list[Path]:
        images = []
        for slide in plan.slides:
            image = project / f"shot-{slide.number}.jpg"
            image.write_bytes(f"slide-{slide.number}".encode())
            images.append(image)
        return images

    def block_problem(self, block: object) -> str | None:
        return None


class HandoffProjectTest(unittest.TestCase):
    """Isolated temporary project with a stubbed Renderer and zero external calls."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.brand_dir = self.root / "brand"
        shutil.copytree(FIXTURE_BRAND, self.brand_dir)
        toml = (self.brand_dir / "brand.toml").read_text()
        (self.brand_dir / "brand.toml").write_text(toml.replace('"tests/fixture/brand/', '"brand/'))
        for state in ("drafts", "approved", "published"):
            (self.root / "content" / state).mkdir(parents=True)
        (self.root / "out").mkdir()
        (self.root / "examples").mkdir()
        self.write_config()
        work_in(self, self.root)
        for cached in (brand.current, brand_texts.project, models._pack_models):
            cached.cache_clear()
            self.addCleanup(cached.cache_clear)
        for patch in (
            mock.patch.dict(renderer.ADAPTERS, {"hyperframes": FakeRenderer}),
            mock.patch("subprocess.run", lambda *a, **k: self.fail(f"ran {a}")),
            mock.patch.object(render, "music", lambda *a: None),
            mock.patch.object(render.loudness, "silent", lambda _: False),
            mock.patch.object(render.loudness, "normalize", lambda _: Loudness(-15.0, -2.0)),
            mock.patch.object(render.motion, "motion", lambda _: None),
            mock.patch.object(render.motion, "problems", lambda _: []),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def write_config(self, language: str = "en", page_type: str = "educational") -> None:
        (self.root / "reelforge.toml").write_text(
            "\n".join(
                [
                    "[folders]",
                    'content = "content"',
                    'renders = "out"',
                    'examples = "examples"',
                    'brand = "brand"',
                    "",
                    "[states]",
                    'drafts = "drafts"',
                    'approved = "approved"',
                    'published = "published"',
                    "",
                    "[page]",
                    f'type = "{page_type}"',
                    f'language = "{language}"',
                    'formats = ["reel", "carousel", "image"]',
                    "",
                ]
            )
        )

    def write_explainer(
        self, post_id: str, slide_count: int = 8, *, with_pose: bool = True, **overrides: object
    ) -> Path:
        folder = self.root / "content" / "drafts" / post_id
        folder.mkdir(parents=True, exist_ok=True)
        words = ("one", "two", "three", "four", "five", "six", "seven", "eight")
        slides = [
            {
                "tag": f"Step {words[n - 1]}",
                "title": f"Point {words[n - 1]}",
                "text": f"Short detail {words[n - 1]} for testing.",
                **({"pose": "spiega" if n % 2 else "indica"} if with_pose else {}),
            }
            for n in range(1, slide_count + 1)
        ]
        copy = {
            "format": "explainer",
            "name": "Compound interest",
            "hook": "Saving every month? Here is what happens. 📈",
            "emoji": "📈",
            "reel_seconds": 60,
            "caption": "  Saving every month? Here is what happens. 📈\n\nDetails inside.  ",
            "slides": slides,
            **overrides,
        }
        (folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        return folder


class FullRenderHandoffTest(HandoffProjectTest):
    def test_full_render_writes_versioned_handoff_json(self) -> None:
        self.write_explainer("post-01", slide_count=8)
        printed, code = run_cli("render", "post-01")
        self.assertEqual(code, 0, code)
        out_folder = (self.root / "out" / "post-01").resolve()
        self.assertTrue(printed.strip().endswith(str(out_folder)))

        handoff_file = out_folder / "handoff.json"
        self.assertTrue(handoff_file.is_file())
        data = json.loads(handoff_file.read_text())

        self.assertNotIn("state", data)
        self.assertEqual(data["handoff_version"], 1)
        self.assertEqual(data["post"], "post-01")
        self.assertEqual(data["name"], "Compound interest")
        self.assertEqual(data["model"], "spiegazione")
        self.assertEqual(data["language"], "en")
        self.assertEqual(
            data["caption"],
            "Saving every month? Here is what happens. 📈\n\nDetails inside.",
        )
        self.assertEqual(data["caption_file"], str((out_folder / "caption.txt").resolve()))
        self.assertEqual(
            data["reel"],
            {
                "file": str((out_folder / "reel.mp4").resolve()),
                "cover_ms": 2700,
                "first_scene_seconds": 3.0,
            },
        )
        # Cover + 8 slides + brand closing = 10 slides; post-2.jpg must precede post-10.jpg.
        expected_slides = [str((out_folder / f"post-{n}.jpg").resolve()) for n in range(1, 11)]
        self.assertEqual(data["carousel"], {"files": expected_slides})
        self.assertEqual(
            data["creative"],
            {
                "hook": "Saving every month? Here is what happens.",
                "outfit": "base",
                "slides": ["copertina", *(["punto"] * 8), "chiusura"],
            },
        )

    def test_unrelated_jpg_files_are_ignored_and_example_renders_handoff(self) -> None:
        trial_dir = self.root / "examples" / "trial-post"
        trial_dir.mkdir(parents=True)
        copy = {
            "format": "explainer",
            "name": "Trial explainer",
            "hook": "Quick question about savings? 💡",
            "emoji": "💡",
            "reel_seconds": 30,
            "caption": "Trial caption.",
            "slides": [
                {"tag": "Idea", "title": "First point", "text": "Short body.", "pose": "spiega"}
            ],
        }
        (trial_dir / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        (trial_dir / "cover-preview.jpg").write_text("ignore")
        (trial_dir / "post-extra.jpg").write_text("ignore")

        _, code = run_cli("render", "trial-post", "--example")
        self.assertEqual(code, 0, code)
        data = json.loads((trial_dir / "handoff.json").read_text())
        self.assertEqual(data["post"], "trial-post")
        self.assertEqual(
            data["carousel"],
            {"files": [str((trial_dir / f"post-{n}.jpg").resolve()) for n in range(1, 4)]},
        )


class PartialRenderHandoffTest(HandoffProjectTest):
    def test_caption_only_render_writes_handoff_with_null_media(self) -> None:
        self.write_explainer("cap-only", slide_count=1)
        out_folder = (self.root / "out" / "cap-only").resolve()
        _, code = run_cli("render", "cap-only", "caption")
        self.assertEqual(code, 0, code)
        data = json.loads((out_folder / "handoff.json").read_text())
        self.assertEqual(
            data["caption"],
            "Saving every month? Here is what happens. 📈\n\nDetails inside.",
        )
        self.assertEqual(data["caption_file"], str((out_folder / "caption.txt").resolve()))
        self.assertIsNone(data["reel"])
        self.assertIsNone(data["carousel"])
        self.assertNotIn("state", data)

    def test_partial_renders_refresh_handoff_and_preserve_sibling_pieces(self) -> None:
        post_dir = self.write_explainer("post-02", slide_count=2)
        out_folder = (self.root / "out" / "post-02").resolve()

        # Carousel alone first: caption_file and reel stay null, caption falls back to copy.json.
        _, code = run_cli("render", "post-02", "carousel")
        self.assertEqual(code, 0, code)
        first = json.loads((out_folder / "handoff.json").read_text())
        self.assertIsNone(first["caption_file"])
        self.assertIsNone(first["reel"])
        self.assertEqual(
            first["caption"],
            "Saving every month? Here is what happens. 📈\n\nDetails inside.",
        )
        self.assertEqual(
            first["carousel"],
            {"files": [str((out_folder / f"post-{n}.jpg").resolve()) for n in range(1, 5)]},
        )

        # Render reel next: carousel metadata remains, reel metadata appears.
        _, code = run_cli("render", "post-02", "reel")
        self.assertEqual(code, 0, code)
        second = json.loads((out_folder / "handoff.json").read_text())
        self.assertEqual(second["carousel"], first["carousel"])
        self.assertIsNone(second["caption_file"])
        self.assertEqual(
            second["reel"],
            {
                "file": str((out_folder / "reel.mp4").resolve()),
                "cover_ms": 2700,
                "first_scene_seconds": 3.0,
            },
        )

        # Render caption only after editing copy.json: reel and carousel stay intact.
        copy_file = post_dir / "copy.json"
        copy = json.loads(copy_file.read_text())
        copy["caption"] = "  Updated caption text.  \n"
        copy_file.write_text(json.dumps(copy, ensure_ascii=False))
        _, code = run_cli("render", "post-02", "caption")
        self.assertEqual(code, 0, code)
        third = json.loads((out_folder / "handoff.json").read_text())
        self.assertEqual(third["caption"], "Updated caption text.")
        self.assertEqual(third["caption_file"], str((out_folder / "caption.txt").resolve()))
        self.assertEqual(third["reel"], second["reel"])
        self.assertEqual(third["carousel"], first["carousel"])
        self.assertNotIn("state", third)


class CreativeAndBrandVariantsTest(HandoffProjectTest):
    def test_brand_without_presenter_sets_outfit_to_null(self) -> None:
        brand_toml = self.brand_dir / "brand.toml"
        text = brand_toml.read_text()
        head, _, tail = text.partition("[presenter]")
        _, _, rest = tail.partition("[blocks]")
        brand_toml.write_text(head + "[blocks]" + rest)
        brand.current.cache_clear()

        self.write_explainer("no-presenter", slide_count=1, with_pose=False)
        _, code = run_cli("render", "no-presenter")
        self.assertEqual(code, 0, code)
        data = json.loads((self.root / "out" / "no-presenter" / "handoff.json").read_text())
        self.assertIsNone(data["creative"]["outfit"])

    def test_explicit_outfit_override_is_recorded(self) -> None:
        shutil.copytree(self.brand_dir / "presenter/base", self.brand_dir / "presenter/linen")
        self.write_explainer("custom-outfit", slide_count=1, outfit="linen")
        _, code = run_cli("render", "custom-outfit")
        self.assertEqual(code, 0, code)
        data = json.loads((self.root / "out" / "custom-outfit" / "handoff.json").read_text())
        self.assertEqual(data["creative"]["outfit"], "linen")

    def test_meme_and_promo_models_populate_creative_and_cover_timing(self) -> None:
        meme_dir = self.root / "content" / "drafts" / "meme-01"
        meme_dir.mkdir(parents=True)
        (meme_dir / "meme.png").write_bytes(b"png")
        (meme_dir / "copy.json").write_text(
            json.dumps(
                {
                    "format": "meme",
                    "name": "Monday deploy",
                    "setup": "Friday release",
                    "hook": "Just a quick fix! 😅",
                    "image": "meme.png",
                    "caption": "Never deploy at five.",
                }
            )
        )
        _, code = run_cli("render", "meme-01")
        self.assertEqual(code, 0, code)
        meme_handoff = json.loads((self.root / "out" / "meme-01" / "handoff.json").read_text())
        self.assertEqual(meme_handoff["model"], "meme")
        self.assertEqual(meme_handoff["reel"]["first_scene_seconds"], 4.0)
        self.assertEqual(meme_handoff["reel"]["cover_ms"], 3700)
        self.assertEqual(meme_handoff["creative"]["slides"], ["immagine"])

        promo_dir = self.root / "content" / "drafts" / "promo-01"
        promo_dir.mkdir(parents=True)
        (promo_dir / "facts.json").write_text(
            json.dumps({"research": [{"url": "https://example.org/p", "fact": "42 teams"}]})
        )
        (promo_dir / "copy.json").write_text(
            json.dumps(
                {
                    "format": "promo",
                    "name": "Launch offer",
                    "hook": "Ready to ship faster? 🚀",
                    "emoji": "🚀",
                    "reel_seconds": 40,
                    "offer": {
                        "tag": "Offer",
                        "title": "Save hours weekly",
                        "text": "Automate your pipeline today.",
                        "pose": "spiega",
                    },
                    "proof": {
                        "tag": "Proof",
                        "title": "Teams onboard",
                        "value": "42",
                        "label": "teams running in production",
                        "source": "https://example.org/p",
                        "pose": "presenta",
                    },
                    "cta": {
                        "tag": "Next",
                        "title": "Start free trial",
                        "text": "Link in bio to get started.",
                        "pose": "indica",
                    },
                    "caption": "Try it today. Link in bio.",
                }
            )
        )
        _, code = run_cli("render", "promo-01")
        self.assertEqual(code, 0, code)
        promo_handoff = json.loads((self.root / "out" / "promo-01" / "handoff.json").read_text())
        self.assertEqual(promo_handoff["model"], "promo")
        self.assertEqual(
            promo_handoff["creative"]["slides"],
            ["copertina", "punto", "punto", "punto", "chiusura"],
        )

    def test_brand_pack_model_with_slides_records_slide_kinds(self) -> None:
        write_post(self.root / "content", "scheda-01", "drafts")
        _, code = run_cli("render", "scheda-01")
        self.assertEqual(code, 0, code)
        data = json.loads((self.root / "out" / "scheda-01" / "handoff.json").read_text())
        self.assertEqual(data["model"], "scheda")
        self.assertEqual(data["name"], "Officine Lumen")
        self.assertEqual(data["creative"]["slides"], ["copertina", "chi"])
        self.assertEqual(data["reel"]["first_scene_seconds"], 3.0)
        self.assertEqual(data["reel"]["cover_ms"], 2700)

    def test_minimal_stub_post_with_existing_reel_does_not_fail(self) -> None:
        # Matches render tests where composed() is stubbed as {"caption": "Nuova"} without slides.
        out_folder = self.root / "out" / "stub-01"
        out_folder.mkdir(parents=True)
        (out_folder / "reel.mp4").write_bytes(b"mp4")
        (out_folder / "post-1.jpg").write_bytes(b"jpg")

        strict_model = models.Model(
            name="strict",
            carousel=lambda post: [{"kind": "copertina"}, *post["slides"]],
            reel=lambda post: [post["slides"][0]],
            compose=lambda *a: {},
        )
        with (
            mock.patch.object(render, "composed", lambda *a: {"caption": "Nuova"}),
            mock.patch("reelforge.handoff.model_of", lambda _: strict_model),
        ):
            render.render("stub-01", self.root / "content", self.root / "out", [render.CAPTION])

        data = json.loads((out_folder / "handoff.json").read_text())
        self.assertEqual(data["name"], "stub-01")
        self.assertEqual(data["caption"], "Nuova")
        self.assertEqual(data["creative"]["slides"], [])
        self.assertEqual(
            data["reel"],
            {
                "file": str((out_folder / "reel.mp4").resolve()),
                "cover_ms": None,
                "first_scene_seconds": None,
            },
        )


if __name__ == "__main__":
    unittest.main()
