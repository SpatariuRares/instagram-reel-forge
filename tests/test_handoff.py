"""Outbound Handoff contract (`handoff.json`, `handoff_version: 1`) written by `render`."""

import dataclasses
import io
import json
import shutil
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from reelforge import (
    brand,
    brand_texts,
    compose,
    config,
    content,
    handoff,
    hyperframes,
    media_probe,
    models,
    plans,
    reference,
    render,
    renderer,
)
from reelforge.loudness import Loudness
from reelforge.media_probe import MemoryProbe

from .examples import run_cli, work_in, write_post
from .test_meme import COPY as MEME_COPY
from .test_meme import write_meme
from .test_voiceover import LENGTH, STARTS, write_timings, write_wav

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_BRAND = ROOT / "tests" / "fixture" / "brand"


class FakeRenderer:
    """Fake Renderer creating a video and JPEG stills without external binaries."""

    name = "fake"

    def carousel(self, project: Path, post: dict, plan: compose.CarouselPlan) -> None:
        pass

    def reel(self, project: Path, post: dict, plan: compose.ReelPlan) -> None:
        pass

    def image(self, project: Path, post: dict, plan: compose.ImagePlan) -> None:
        pass

    def snapshot(self, project: Path, plan: compose.ImagePlan) -> Path:
        image = project / "shot.jpg"
        image.write_bytes(b"standalone image")
        return image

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
            mock.patch.object(media_probe, "FFMPEG", MemoryProbe()),
            mock.patch.object(render, "music", lambda *a: None),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def write_config(
        self,
        language: str = "en",
        page_type: str = "educational",
        formats: tuple[str, ...] | None = ("reel", "carousel", "image"),
    ) -> None:
        (self.root / "reelforge.toml").write_text(
            "\n".join(
                [
                    "[folders]",
                    'content = "content"',
                    'renders = "out"',
                    'examples = "examples"',
                    'brand = "brand"',
                    'reference = "reference"',
                    "",
                    "[states]",
                    'drafts = "drafts"',
                    'approved = "approved"',
                    'published = "published"',
                    "",
                    "[page]",
                    f'type = "{page_type}"',
                    f'language = "{language}"',
                    *([f"formats = {json.dumps(formats)}"] if formats is not None else []),
                    "",
                ]
            )
        )
        config.project.cache_clear()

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


class ConfiguredFormatsTest(HandoffProjectTest):
    def test_fill_and_render_build_only_the_configured_formats_or_preset_defaults(self) -> None:
        write_meme(self.root / "content/drafts", MEME_COPY)
        for index, (page_type, configured, expected) in enumerate(
            (
                ("educational", ("image",), {"image"}),
                ("meme", None, {"image", "reel"}),
                ("educational", ("reel",), {"reel"}),
                ("educational", None, {"reel", "carousel"}),
                ("promotional", None, {"reel", "carousel"}),
                ("educational", ("reel", "carousel", "image"), {"reel", "carousel", "image"}),
                ("educational", ("carousel",), {"carousel"}),
            )
        ):
            with self.subTest(page_type=page_type, configured=configured):
                post = "lunedi" if page_type == "meme" else f"post-{index:02}"
                if post != "lunedi":
                    source = self.write_explainer(post)
                    if "reel" not in expected:
                        (source / "voices").mkdir()
                        (source / "voices/voice.wav").write_bytes(b"missing timings")
                self.write_config(page_type=page_type, formats=configured)
                media = {"caption.txt", "handoff.json"}
                if "reel" in expected:
                    media.add("reel.mp4")
                if "image" in expected:
                    media.add("image.jpg")
                if "carousel" in expected:
                    media.update(f"post-{n}.jpg" for n in range(1, 11))
                for command in ("fill", "render"):
                    with self.subTest(command=command):
                        out = self.root / f"{command}-{index}"
                        output = out / post
                        with mock.patch.object(render, "music") as music:
                            printed, code = run_cli(
                                command, post, f"--content={self.root / 'content'}", f"--out={out}"
                            )
                            self.assertEqual(code, 0, code)
                            # The reel plan finds its music when filled and again when
                            # rendered, for the audio check (render.render_reel).
                            calls = 2 if command == "render" else 1
                            self.assertEqual(music.call_count, calls * ("reel" in expected))
                        lines = [str(output / f) for f in expected]
                        contents = expected.copy()
                        if command == "render":
                            lines.append(str(output))
                            contents |= media
                            saved = json.loads((output / "handoff.json").read_text())
                            self.assertEqual((saved["post"], saved["handoff_version"]), (post, 1))
                            self.assertEqual(
                                saved["image"],
                                {"file": str(output / "image.jpg")}
                                if "image" in expected
                                else None,
                            )
                        self.assertCountEqual(printed.splitlines(), lines)
                        self.assertEqual({path.name for path in output.iterdir()}, contents)
                        self.assertFalse((self.root / "out" / post).exists())

    def test_sync_and_reference_build_each_example_in_the_configured_formats_only(self) -> None:
        self.write_config(formats=("image",))
        facts = self.brand_dir / "esempi/scheda/facts.json"
        facts.write_text(facts.read_text().replace("tests/fixture/brand/", "brand/"))
        examples = ("scheda", "explainer")
        for command, target in (("sync", "out/preview"), ("reference", "reference")):
            with (
                self.subTest(command=command),
                mock.patch.dict(renderer.ADAPTERS, {"hyperframes": hyperframes.HyperFrames}),
            ):
                parent = self.root / target
                printed, code = run_cli(command)
                self.assertEqual(code, 0, code)
                if command == "sync":
                    self.assertCountEqual(
                        printed.splitlines(), [str(parent / model / "image") for model in examples]
                    )
                else:
                    self.assertEqual(printed, f"{parent}\n")
                    self.assertEqual(reference.differences(), [])

                for model in examples:
                    folder = parent / model
                    self.assertEqual({path.name for path in folder.iterdir()}, {"image"})
                    self.assertTrue((folder / "image/index.html").is_file())

    def test_partial_render_honors_explicit_pieces_even_when_not_configured(self) -> None:
        for index, (arg, format, configured, file) in enumerate(
            (
                ("reel", "reel", ("image",), "reel.mp4"),
                ("carousel", "carousel", ("reel",), "post-1.jpg"),
                ("carosello", "carousel", ("reel",), "post-1.jpg"),
                ("image", "image", ("reel",), "image.jpg"),
                ("image", "image", ("reel",), "image.jpg"),
                ("didascalia", None, ("reel",), "caption.txt"),
            )
        ):
            with self.subTest(arg):
                self.write_config(formats=configured)
                post = f"post-{index:02}"
                copy = self.write_explainer(post)
                examples = self.root / "examples"
                example = examples / post
                copy.rename(example)
                if format != "reel":
                    (example / "voices").mkdir()
                    (example / "voices/voice.wav").write_bytes(b"missing timings")
                (example / "handoff.json").write_text("{}")

                with mock.patch.object(render, "music") as music:
                    printed, code = run_cli("render", post, arg, "--example")
                    self.assertEqual(code, 0, code)
                    expected_lines = [str(example / format)] if format else []
                    self.assertEqual(printed.splitlines(), [*expected_lines, str(example)])
                    # Filled and rendered: the reel plan finds its music both times.
                    self.assertEqual(music.call_count, 2 * (format == "reel"))

                expected_folders = {"voices"} if format != "reel" else set()
                if format:
                    expected_folders.add(format)
                self.assertEqual(
                    {path.name for path in example.iterdir() if path.is_dir()}, expected_folders
                )
                self.assertTrue((example / file).is_file())
                payload = json.loads((example / "handoff.json").read_text())
                self.assertEqual(payload["post"], post)
                self.assertFalse((self.root / "out" / post).exists())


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
        self.assertEqual(data["model"], "explainer")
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
                "slides": ["cover", *(["point"] * 8), "closing"],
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


class RecordingRenderer(FakeRenderer):
    """The fake Renderer remembering the reel plans the Engine handed it."""

    reels: list[compose.ReelPlan] = []

    def reel(self, project: Path, post: dict, plan: compose.ReelPlan) -> None:
        self.reels.append(plan)


class ReelPlanCoverTimingTest(HandoffProjectTest):
    """Handoff takes the cover timing from the first scene of the reel plan the Renderer got."""

    def setUp(self) -> None:
        super().setUp()
        RecordingRenderer.reels = []
        for patch in (
            mock.patch.dict(renderer.ADAPTERS, {"hyperframes": RecordingRenderer}),
            # A voiced reel is normalized: the correction brings it to the social level.
            mock.patch.object(media_probe, "FFMPEG", MemoryProbe(corrected=Loudness(-15.0, -2.0))),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def render(self, post: str) -> dict:
        """`render` (which fills first) of `post`; the reel of its handoff.json."""
        _, code = run_cli("render", post)
        self.assertEqual(code, 0, code)
        return json.loads((self.root / "out" / post / "handoff.json").read_text())["reel"]

    def test_voiced_reel_cover_timing_follows_the_first_voiced_scene(self) -> None:
        folder = self.write_explainer("post-01")
        # The second script block starts at 2.5 s: the cover lasts 2.5 s, not its 3 s of reading.
        write_wav(folder / "voices/voice.wav", LENGTH)
        write_timings(folder / "voices/timings.json", STARTS)
        reel = self.render("post-01")
        (plan,) = RecordingRenderer.reels
        self.assertEqual(plan.scenes[0].seconds, 2.5)
        self.assertEqual(reel["first_scene_seconds"], plan.scenes[0].seconds)
        self.assertEqual(reel["cover_ms"], 2200)

    def test_unvoiced_reel_cover_timing_stays_the_first_block_reading_time(self) -> None:
        self.write_explainer("post-01")
        reel = self.render("post-01")
        (plan,) = RecordingRenderer.reels
        self.assertEqual(plan.scenes[0].seconds, 3.0)
        self.assertEqual((reel["first_scene_seconds"], reel["cover_ms"]), (3.0, 2700))


class HandedReelPlanTest(HandoffProjectTest):
    """Handoff takes the cover timing from the reel Scene Plan `render` built and hands it."""

    def test_handoff_reads_the_cover_timing_from_the_reel_scene_plan_it_is_handed(self) -> None:
        folder = self.write_explainer("post-01")
        post = content.composed("post-01", self.root / "content")
        out_folder = self.root / "out/post-01"
        out_folder.mkdir(parents=True)
        (out_folder / "reel.mp4").write_bytes(b"mp4")
        reel = plans.of("post-01", post, self.root / "content", [plans.REEL]).reel
        first = dataclasses.replace(reel.scenes[0], seconds=7.5)
        handed = dataclasses.replace(reel, scenes=(first, *reel.scenes[1:]))
        # A Voiceover that would stop a rebuild: Handoff must not build the plan again.
        (folder / "voices").mkdir()
        (folder / "voices/voice.wav").write_bytes(b"no timings")
        data = handoff.build("post-01", post, self.root / "content", out_folder, reel=handed)
        self.assertEqual(
            (data["reel"]["first_scene_seconds"], data["reel"]["cover_ms"]), (7.5, 7200)
        )

    def test_a_voiceover_that_cannot_be_planned_stops_handoff_instead_of_null_timings(
        self,
    ) -> None:
        folder = self.write_explainer("post-01")
        out_folder = self.root / "out/post-01"
        out_folder.mkdir(parents=True)
        (out_folder / "reel.mp4").write_bytes(b"mp4")
        (folder / "voices").mkdir()
        (folder / "voices/voice.wav").write_bytes(b"no timings")
        with self.assertRaises(SystemExit) as stop:
            render.render("post-01", self.root / "content", self.root / "out", [render.CAPTION])
        self.assertIn("the voiceover needs both", str(stop.exception))


class PreparedReelMusicTest(ReelPlanCoverTimingTest):
    """The music of the reel plan the Renderer gets: lower under a Voiceover."""

    def prepare(self, source: str | None = "assets/music.mp3") -> compose.ReelPlan:
        """`fill` of the reel of post-01 with the music `source`; the reel plan the Renderer
        got."""
        with (
            mock.patch.object(render, "music", lambda *a: source),
            redirect_stdout(io.StringIO()),
        ):
            render.prepare("post-01", formats=("reel",))
        (plan,) = RecordingRenderer.reels
        return plan

    def test_a_voiced_reel_has_the_music_lower_under_the_voiceover(self) -> None:
        folder = self.write_explainer("post-01")
        write_wav(folder / "voices/voice.wav", LENGTH)
        write_timings(folder / "voices/timings.json", STARTS)
        plan = self.prepare()
        self.assertEqual(plan.music.volume, 0.3)
        self.assertEqual((plan.music.src, plan.music.seconds), ("assets/music.mp3", plan.seconds))

    def test_an_unvoiced_reel_has_the_music_at_its_normal_volume(self) -> None:
        self.write_explainer("post-01")
        plan = self.prepare()
        self.assertEqual(plan.music.volume, 0.8)
        self.assertEqual((plan.music.src, plan.music.seconds), ("assets/music.mp3", plan.seconds))

    def test_without_a_music_source_the_reel_plan_has_no_music(self) -> None:
        self.write_explainer("post-01")
        self.assertIsNone(self.prepare(None).music)

    def test_partial_renders_give_a_voiced_reel_the_cover_timing_of_a_full_render(self) -> None:
        folder = self.write_explainer("post-01")
        write_wav(folder / "voices/voice.wav", LENGTH)
        write_timings(folder / "voices/timings.json", STARTS)
        full = self.render("post-01")
        self.assertEqual((full["first_scene_seconds"], full["cover_ms"]), (2.5, 2200))
        handoff = self.root / "out/post-01/handoff.json"
        for piece in ("reel", "caption"):
            _, code = run_cli("render", "post-01", piece)
            self.assertEqual(code, 0, code)
            self.assertEqual(json.loads(handoff.read_text())["reel"], full, piece)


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
        self.assertIsNone(data["image"])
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

        # A dedicated image is independent of the carousel already on disk.
        self.assertIsNone(first["image"])
        self.assertEqual(run_cli("render", "post-02", "image")[1], 0)
        with_image = json.loads((out_folder / "handoff.json").read_text())
        self.assertEqual(with_image, first | {"image": {"file": str(out_folder / "image.jpg")}})

        # Render reel next: carousel and image metadata remain, reel metadata appears.
        _, code = run_cli("render", "post-02", "reel")
        self.assertEqual(code, 0, code)
        second = json.loads((out_folder / "handoff.json").read_text())
        self.assertEqual(second["carousel"], first["carousel"])
        self.assertEqual(second["image"], with_image["image"])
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
        self.assertEqual(third["image"], with_image["image"])
        self.assertEqual((out_folder / "image.jpg").read_bytes(), b"standalone image")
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
        self.assertEqual(meme_handoff["creative"]["slides"], ["image"])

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
            ["cover", "point", "point", "point", "closing"],
        )

    def test_brand_pack_model_with_slides_records_slide_kinds(self) -> None:
        write_post(self.root / "content", "scheda-01", "drafts")
        _, code = run_cli("render", "scheda-01")
        self.assertEqual(code, 0, code)
        data = json.loads((self.root / "out" / "scheda-01" / "handoff.json").read_text())
        self.assertEqual(data["model"], "scheda")
        self.assertEqual(data["name"], "Officine Lumen")
        self.assertEqual(data["creative"]["slides"], ["cover", "who"])
        self.assertEqual(data["reel"]["first_scene_seconds"], 3.0)
        self.assertEqual(data["reel"]["cover_ms"], 2700)

    def test_brand_pack_model_without_slides_key_still_records_slide_kinds(self) -> None:
        self.write_explainer("no-slides-model", slide_count=1)
        out_folder = self.root / "out" / "no-slides-model"
        out_folder.mkdir(parents=True)
        (out_folder / "post-1.jpg").write_bytes(b"jpg")

        custom_model = models.Model(
            name="custom-card",
            carousel=lambda post: [{"kind": "cover"}, {"kind": "point"}],
            reel=lambda post: [{"kind": "cover"}],
            compose=lambda *a: {},
        )
        with (
            mock.patch.object(
                render, "composed", lambda *a: {"name": "Custom", "hook": "Hook?", "caption": "Cap"}
            ),
            mock.patch("reelforge.handoff.model_of", lambda _: custom_model),
        ):
            render.render(
                "no-slides-model", self.root / "content", self.root / "out", [render.CAPTION]
            )

        data = json.loads((out_folder / "handoff.json").read_text())
        self.assertEqual(data["model"], "custom-card")
        self.assertEqual(data["creative"]["slides"], ["cover", "point"])

    def write_image_model(self) -> None:
        (self.brand_dir / "models/scheda.py").write_text(
            textwrap.dedent(
                """\
                from reelforge.models import Model

                def carousel(post):
                    if "carousel_detail" not in post:
                        raise ValueError("a carousel requires carousel_detail")
                    return [{"kind": "cover"}, {"kind": "point"}]

                MODEL = Model(
                    name="scheda",
                    carousel=carousel,
                    reel=lambda post: [],
                    compose=lambda cf, folder, copy: copy,
                    image=lambda post: {"kind": "cover"},
                )
                """
            )
        )

    def test_custom_image_handoff_does_not_require_carousel_fields(self) -> None:
        self.write_image_model()
        for formats, name, pieces, expected_slides in (
            (("image",), "image-only", (), []),
            (("carousel",), "explicit-image", ("image",), []),
            (("image",), "shared-copy", (), ["cover", "point"]),
        ):
            with self.subTest(name):
                self.write_config(formats=formats)
                post = self.root / "content/drafts" / name
                post.mkdir()
                copy = {"name": name, "hook_text": "A hook", "caption": "A caption"}
                if name == "shared-copy":
                    copy["carousel_detail"] = "A detail"
                (post / "copy.json").write_text(json.dumps(copy))

                folder = self.root / "out" / name
                printed, code = run_cli("render", name, *pieces)
                expected = f"{folder / 'image'}\n{folder}\n"
                self.assertEqual((printed, code), (expected, 0))
                image = folder / "image.jpg"
                self.assertEqual(image.read_bytes(), b"standalone image")
                data = json.loads((folder / "handoff.json").read_text())
                self.assertEqual(data["image"], {"file": str(image)})
                self.assertEqual(data["creative"]["slides"], expected_slides)
                self.assertIsNone(data["carousel"])
                if not pieces:
                    printed, code = run_cli("handoff", name, "--json")
                    self.assertEqual(code, 0)
                    live = json.loads(printed)
                    self.assertTrue(live["ready"])
                    self.assertEqual(live["creative"], data["creative"])

    def test_requesting_carousel_still_requires_the_custom_models_carousel_fields(self) -> None:
        self.write_image_model()
        self.write_config(formats=("image", "carousel"))
        post = self.root / "content/drafts/carousel"
        post.mkdir()
        (post / "copy.json").write_text('{"caption": "A caption"}')
        for pieces in ((), ("carousel",)):
            with self.subTest(pieces):
                with self.assertRaisesRegex(ValueError, "a carousel requires carousel_detail"):
                    run_cli("render", "carousel", *pieces)
                self.assertFalse((self.root / "out/carousel/handoff.json").exists())

    def test_minimal_stub_post_with_existing_reel_does_not_fail(self) -> None:
        # Matches render tests where composed() is stubbed as {"caption": "Nuova"} without slides.
        out_folder = self.root / "out" / "stub-01"
        out_folder.mkdir(parents=True)
        (out_folder / "reel.mp4").write_bytes(b"mp4")
        (out_folder / "post-1.jpg").write_bytes(b"jpg")

        strict_model = models.Model(
            name="strict",
            carousel=lambda post: [{"kind": "cover"}, *post["slides"]],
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


class HandoffCliTest(HandoffProjectTest):
    def test_handoff_json_reports_live_state_and_readiness_across_transitions(self) -> None:
        self.write_explainer("post-01", slide_count=2)
        out_folder = (self.root / "out" / "post-01").resolve()

        raw, code = run_cli("handoff", "post-01", "--json")
        self.assertEqual(code, 0, code)
        initial = json.loads(raw)
        self.assertEqual(initial["handoff_version"], 1)
        self.assertEqual(initial["post"], "post-01")
        self.assertEqual(initial["name"], "Compound interest")
        self.assertEqual(initial["model"], "explainer")
        self.assertEqual(initial["language"], "en")
        self.assertEqual(initial["state"], "drafts")
        self.assertFalse(initial["ready"])
        self.assertEqual(initial["missing"], ["reel", "carousel", "image", "caption"])
        self.assertIsNone(initial["reel"])
        self.assertIsNone(initial["carousel"])
        self.assertIsNone(initial["caption_file"])
        self.assertEqual(
            initial["caption"],
            "Saving every month? Here is what happens. 📈\n\nDetails inside.",
        )

        _, render_partial_code = run_cli("render", "post-01", "carousel")
        self.assertEqual(render_partial_code, 0, render_partial_code)
        partial = json.loads(run_cli("handoff", "post-01", "--json")[0])
        self.assertEqual(partial["state"], "drafts")
        self.assertFalse(partial["ready"])
        self.assertEqual(partial["missing"], ["reel", "image", "caption"])
        self.assertIsNotNone(partial["carousel"])

        _, render_code = run_cli("render", "post-01")
        self.assertEqual(render_code, 0, render_code)
        rendered = json.loads(run_cli("handoff", "post-01", "--json")[0])
        self.assertEqual(rendered["state"], "drafts")
        self.assertTrue(rendered["ready"])
        self.assertEqual(rendered["missing"], [])
        self.assertIsNotNone(rendered["reel"])
        self.assertIsNotNone(rendered["carousel"])
        self.assertEqual(rendered["caption_file"], str((out_folder / "caption.txt").resolve()))

        _, approve_code = run_cli("approve", "post-01")
        self.assertEqual(approve_code, 0, approve_code)
        approved_data = json.loads(run_cli("handoff", "post-01", "--json")[0])
        self.assertEqual(approved_data["state"], "approved")
        self.assertTrue(approved_data["ready"])
        self.assertEqual(approved_data["missing"], [])

        on_disk = json.loads((out_folder / "handoff.json").read_text())
        self.assertNotIn("state", on_disk)
        self.assertNotIn("ready", on_disk)
        self.assertNotIn("missing", on_disk)

        _, pub_code = run_cli("mark-published", "post-01")
        self.assertEqual(pub_code, 0, pub_code)
        published_data = json.loads(run_cli("handoff", "post-01", "--json")[0])
        self.assertEqual(published_data["state"], "published")
        self.assertTrue(published_data["ready"])
        self.assertEqual(published_data["missing"], [])

    def test_handoff_human_summary_example_and_folder_overrides(self) -> None:
        self.write_explainer("post-01", slide_count=2)

        summary_before, code_before = run_cli("handoff", "post-01")
        self.assertEqual(code_before, 0, code_before)
        self.assertIn("post: post-01", summary_before)
        self.assertIn("state: drafts", summary_before)
        self.assertIn("ready: no (missing reel, carousel, image, caption)", summary_before)

        _, render_code = run_cli("render", "post-01")
        self.assertEqual(render_code, 0, render_code)
        _, approve_code = run_cli("approve", "post-01")
        self.assertEqual(approve_code, 0, approve_code)

        summary_after, code_after = run_cli("handoff", "post-01")
        self.assertEqual(code_after, 0, code_after)
        self.assertIn("post: post-01", summary_after)
        self.assertIn("name: Compound interest", summary_after)
        self.assertIn("state: approved", summary_after)
        self.assertIn("model: explainer, in en", summary_after)
        self.assertIn("ready: yes", summary_after)
        self.assertIn("reel.mp4", summary_after)
        self.assertIn("carousel: 4 slides", summary_after)
        self.assertIn("caption.txt", summary_after)
        self.assertIn(f"image: {self.root / 'out/post-01/image.jpg'}", summary_after.splitlines())

        trial_dir = self.root / "examples" / "trial-post"
        trial_dir.mkdir(parents=True)
        (trial_dir / "copy.json").write_text(
            json.dumps(
                {
                    "format": "explainer",
                    "name": "Trial explainer",
                    "hook": "Quick question about savings? 💡",
                    "emoji": "💡",
                    "reel_seconds": 30,
                    "caption": "Trial caption.",
                    "slides": [
                        {
                            "tag": "Idea",
                            "title": "First point",
                            "text": "Short body.",
                            "pose": "spiega",
                        }
                    ],
                }
            )
        )
        _, trial_render_code = run_cli("render", "trial-post", "--example")
        self.assertEqual(trial_render_code, 0, trial_render_code)

        trial_raw, trial_code = run_cli("handoff", "trial-post", "--example", "--json")
        self.assertEqual(trial_code, 0, trial_code)
        trial_data = json.loads(trial_raw)
        self.assertIsNone(trial_data["state"])
        self.assertTrue(trial_data["ready"])
        self.assertEqual(trial_data["image"], {"file": str(trial_dir / "image.jpg")})
        self.assertEqual(trial_data["missing"], [])

        trial_text, trial_text_code = run_cli("handoff", "trial-post", "--example")
        self.assertEqual(trial_text_code, 0, trial_text_code)
        self.assertIn("state: none", trial_text)
        self.assertIn("ready: yes", trial_text)

        custom_content = self.root / "external-content"
        custom_out = self.root / "external-out"
        write_post(custom_content, "scheda-ext", "approved")
        _, ext_render_code = run_cli(
            "render",
            "scheda-ext",
            f"--content={custom_content}",
            f"--out={custom_out}",
        )
        self.assertEqual(ext_render_code, 0, ext_render_code)
        ext_raw, ext_code = run_cli(
            "handoff",
            "scheda-ext",
            f"--content={custom_content}",
            f"--out={custom_out}",
            "--json",
        )
        self.assertEqual(ext_code, 0, ext_code)
        ext_data = json.loads(ext_raw)
        self.assertEqual(ext_data["state"], "approved")
        self.assertTrue(ext_data["ready"])
        self.assertEqual(
            ext_data["reel"]["file"],
            str((custom_out / "scheda-ext/reel.mp4").resolve()),
        )
        self.assertEqual(ext_data["image"], {"file": str(custom_out / "scheda-ext/image.jpg")})

    def test_handoff_approved_lists_sorted_approved_posts_and_empty_folder(self) -> None:
        empty_json, code_json = run_cli("handoff", "--approved", "--json")
        self.assertEqual(code_json, 0, code_json)
        self.assertEqual(json.loads(empty_json), [])

        empty_text, code_text = run_cli("handoff", "--approved")
        self.assertEqual(code_text, 0, code_text)
        self.assertEqual(empty_text, "no approved posts\n")

        shutil.rmtree(self.root / "content" / "approved")
        missing_dir_json, code_missing = run_cli("handoff", "--approved", "--json")
        self.assertEqual(code_missing, 0, code_missing)
        self.assertEqual(json.loads(missing_dir_json), [])

        for post_id in ("zeta-02", "alpha-01", "beta-03", "draft-only", "pub-only"):
            self.write_explainer(post_id, slide_count=1, name=f"Post {post_id}")
        for post_id in ("zeta-02", "alpha-01", "beta-03"):
            self.assertEqual(run_cli("approve", post_id)[1], 0)
        self.assertEqual(run_cli("mark-published", "pub-only")[1], 0)

        self.assertEqual(run_cli("render", "alpha-01")[1], 0)
        self.assertEqual(run_cli("render", "beta-03", "carousel")[1], 0)

        raw, code = run_cli("handoff", "--approved", "--json")
        self.assertEqual(code, 0, code)
        items = json.loads(raw)
        self.assertEqual([item["post"] for item in items], ["alpha-01", "beta-03", "zeta-02"])
        self.assertTrue(all(item["state"] == "approved" for item in items))
        self.assertEqual(items[0]["ready"], True)
        self.assertEqual(items[0]["missing"], [])
        self.assertEqual(items[1]["ready"], False)
        self.assertEqual(items[1]["missing"], ["reel", "image", "caption"])
        self.assertEqual(items[2]["ready"], False)
        self.assertEqual(items[2]["missing"], ["reel", "carousel", "image", "caption"])

        summary, summary_code = run_cli("handoff", "--approved")
        self.assertEqual(summary_code, 0, summary_code)
        lines = summary.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("alpha-01:"), lines[0])
        self.assertIn("ready", lines[0])
        self.assertTrue(lines[1].startswith("beta-03:"), lines[1])
        self.assertIn("reel, image, caption", lines[1])
        self.assertTrue(lines[2].startswith("zeta-02:"), lines[2])
        self.assertIn("reel, carousel, image, caption", lines[2])

    def test_handoff_respects_page_formats_and_localized_state_folder_names(self) -> None:
        config_text = (self.root / "reelforge.toml").read_text()
        config_text = (
            config_text.replace('drafts = "drafts"', 'drafts = "bozze"')
            .replace('approved = "approved"', 'approved = "approvati"')
            .replace('published = "published"', 'published = "pubblicati"')
            .replace('formats = ["reel", "carousel", "image"]', 'formats = ["image"]')
        )
        (self.root / "reelforge.toml").write_text(config_text)
        from reelforge import config as cfg

        cfg.project.cache_clear()

        (self.root / "content" / "approvati").mkdir(parents=True, exist_ok=True)
        write_post(self.root / "content", "scheda-img", "approvati")

        before_raw, before_code = run_cli("handoff", "--approved", "--json")
        self.assertEqual(before_code, 0, before_code)
        [before] = json.loads(before_raw)
        self.assertEqual(before["state"], "approved")
        self.assertFalse(before["ready"])
        self.assertEqual(before["missing"], ["image", "caption"])
        self.assertIsNone(before["image"])

        out_dir = self.root / "out" / "scheda-img"
        out_dir.mkdir(parents=True)
        (out_dir / "post-1.jpg").write_bytes(b"jpg")
        (out_dir / "caption.txt").write_text("Caption.\n")
        # A carousel slide cannot satisfy the image requirement in either live command.
        for args in (("scheda-img",), ("--approved",)):
            with self.subTest(args=args):
                raw, code = run_cli("handoff", *args, "--json")
                self.assertEqual(code, 0, code)
                payload = json.loads(raw)
                item = payload[0] if args == ("--approved",) else payload
                self.assertEqual(
                    (item["ready"], item["missing"], item["image"]), (False, ["image"], None)
                )
                summary, code = run_cli("handoff", *args)
                self.assertEqual(code, 0, code)
                self.assertIn("missing image", summary)
                self.assertNotIn("image:", summary)

        # The standalone image satisfies image-only readiness with no carousel slides.
        (out_dir / "post-1.jpg").unlink()
        (out_dir / "image.jpg").write_bytes(b"standalone")
        for args in (("scheda-img",), ("--approved",)):
            with self.subTest(args=args):
                raw, code = run_cli("handoff", *args, "--json")
                self.assertEqual(code, 0, code)
                payload = json.loads(raw)
                item = payload[0] if args == ("--approved",) else payload
                self.assertEqual(
                    (item["ready"], item["missing"], item["image"]),
                    (True, [], {"file": str(out_dir / "image.jpg")}),
                )

        # Requiring both formats must not let a standalone image substitute for slides.
        (self.root / "reelforge.toml").write_text(
            config_text.replace('formats = ["image"]', 'formats = ["image", "carousel"]')
        )
        cfg.project.cache_clear()
        raw, code = run_cli("handoff", "scheda-img", "--json")
        self.assertEqual(code, 0, code)
        item = json.loads(raw)
        self.assertFalse(item["ready"])
        self.assertEqual(item["missing"], ["carousel"])

        # Reel-only page requires only reel.mp4 and caption.txt, never carousel slides.
        (self.root / "reelforge.toml").write_text(
            config_text.replace('formats = ["image"]', 'formats = ["reel"]')
        )
        cfg.project.cache_clear()
        self.write_explainer("reel-only", slide_count=1)
        (self.root / "content" / "bozze" / "reel-only").mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            self.root / "content" / "drafts" / "reel-only",
            self.root / "content" / "bozze" / "reel-only",
            dirs_exist_ok=True,
        )
        shutil.rmtree(self.root / "content" / "drafts")
        reel_out = self.root / "out" / "reel-only"
        reel_out.mkdir(parents=True)
        (reel_out / "caption.txt").write_text("Caption.\n")
        partial_reel = json.loads(run_cli("handoff", "reel-only", "--json")[0])
        self.assertFalse(partial_reel["ready"])
        self.assertEqual(partial_reel["missing"], ["reel"])
        (reel_out / "reel.mp4").write_bytes(b"mp4")
        ready_reel = json.loads(run_cli("handoff", "reel-only", "--json")[0])
        self.assertTrue(ready_reel["ready"])
        self.assertEqual(ready_reel["missing"], [])

    def test_handoff_errors_exit_nonzero_with_one_line_message(self) -> None:
        # Unknown post
        out, code = run_cli("handoff", "missing-post")
        self.assertEqual(out, "")
        self.assertIsInstance(code, str)
        self.assertNotIn("\n", code)
        self.assertTrue(code.startswith("missing-post: not found in "), code)

        # Duplicate state
        self.write_explainer("dup-post", slide_count=1)
        shutil.copytree(
            self.root / "content" / "drafts" / "dup-post",
            self.root / "content" / "approved" / "dup-post",
        )
        dup_out, dup_code = run_cli("handoff", "dup-post")
        self.assertEqual(dup_out, "")
        self.assertIsInstance(dup_code, str)
        self.assertNotIn("\n", dup_code)
        self.assertIn("dup-post: in more than one state", dup_code)
        self.assertIn(str((self.root / "content" / "drafts" / "dup-post").resolve()), dup_code)
        self.assertIn(str((self.root / "content" / "approved" / "dup-post").resolve()), dup_code)

        # Duplicate state also stops --approved
        dup_app_out, dup_app_code = run_cli("handoff", "--approved", "--json")
        self.assertEqual(dup_app_out, "")
        self.assertEqual(dup_app_code, dup_code)

        # Missing copy.json (stateful and stateless)
        empty_draft = self.root / "content" / "drafts" / "no-copy"
        empty_draft.mkdir(parents=True)
        nc_out, nc_code = run_cli("handoff", "no-copy")
        self.assertEqual(nc_out, "")
        self.assertEqual(nc_code, f"no-copy: copy.json is missing in {empty_draft}")

        empty_example = self.root / "examples" / "no-copy-ex"
        empty_example.mkdir(parents=True)
        ex_out, ex_code = run_cli("handoff", "no-copy-ex", "--example")
        self.assertEqual(ex_out, "")
        self.assertEqual(ex_code, f"no-copy-ex: copy.json is missing in {empty_example}")

        # Unsafe identifiers
        for bad in ("", "..", "../x"):
            with self.subTest(bad=bad):
                bad_out, bad_code = run_cli("handoff", bad)
                self.assertEqual(bad_out, "")
                self.assertIsInstance(bad_code, str)
                self.assertNotIn("\n", bad_code)
                self.assertEqual(
                    bad_code,
                    f"«{bad}» is not a post identifier: it needs a folder name of letters, "
                    "digits, «.», «_» and «-», starting with a letter or a digit",
                )

        # Malformed copy.json
        bad_json_dir = self.root / "content" / "drafts" / "broken-json"
        bad_json_dir.mkdir(parents=True)
        (bad_json_dir / "copy.json").write_text("{broken")
        bj_out, bj_code = run_cli("handoff", "broken-json")
        self.assertEqual(bj_out, "")
        self.assertIsInstance(bj_code, str)
        self.assertNotIn("\n", bj_code)
        self.assertIn(str(bad_json_dir / "copy.json"), bj_code)

        # Unknown option / missing argument prints usage
        from reelforge import cli as engine

        for argv in (["handoff"], ["handoff", "--bogus"], ["handoff", "post-01", "--bogus"]):
            with self.subTest(argv=argv):
                u_out, u_code = run_cli(*argv)
                self.assertEqual(u_out, "")
                self.assertEqual(u_code, engine.USAGE)


if __name__ == "__main__":
    unittest.main()
