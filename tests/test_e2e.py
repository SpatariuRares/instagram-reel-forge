"""The whole path of a first post, end to end and with nothing mocked: from an empty folder,
`reelforge init` with the example brand pack and the example source of facts, then facts, the
example copy.json, check, fill and render, to the reel as MP4, the slides as JPEG and the caption.

The example brand pack supplies no audio, so the reel has no audio stream:
the render must still finish. It runs the real HyperFrames (npx, the version the format pins) and
ffmpeg, so it needs both and the network the first time; without them it is skipped (the CI)."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from reelforge import loudness, media_probe

from . import test_audio

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
POST = "compound-interest"


def streams(media: Path) -> list[dict]:
    """The streams of a media file, as ffprobe sees them."""
    done = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", media],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)["streams"]


@unittest.skipUnless(
    shutil.which("npx") and shutil.which("ffmpeg") and shutil.which("ffprobe"),
    "needs npx and ffmpeg",
)
class FirstPostRenderTest(unittest.TestCase):
    expected_streams = ["video"]

    @classmethod
    def configure_audio(cls) -> None:
        """The default example supplies no audio."""

    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        source = (
            f"{sys.executable} {EXAMPLES / 'facts/from_file.py'} {EXAMPLES / 'facts/facts.json'}"
        )
        cls.run_ok(
            "init",
            "--language",
            "en",
            "--brand-from",
            str(EXAMPLES / "brand"),
            "--post-type",
            "explainer",
            "--facts-command",
            f"explainer={source}",
        )
        cls.configure_audio()
        cls.run_ok("facts", "explainer", POST)
        cls.copy = EXAMPLES / "posts" / POST / "copy.json"
        shutil.copy(cls.copy, cls.root / "content/drafts" / POST)
        cls.run_ok("check", POST)
        cls.run_ok("fill", POST)
        cls.run_ok("render", POST)
        cls.out = cls.root / "out" / POST

    @classmethod
    def run_ok(cls, *argv: str) -> None:
        """`reelforge <argv>` in the project; a failure stops the class with its output."""
        done = subprocess.run(
            [sys.executable, "-m", "reelforge", *argv],
            cwd=cls.root,
            capture_output=True,
            text=True,
            check=False,
            timeout=600,
        )
        if done.returncode != 0:
            raise AssertionError(
                f"reelforge {' '.join(argv)} exited {done.returncode}\n{done.stdout}{done.stderr}"
            )

    def test_the_reel_is_a_vertical_video_with_only_the_expected_streams(self) -> None:
        found = {s["codec_type"]: s for s in streams(self.out / "reel.mp4")}
        self.assertEqual(sorted(found), self.expected_streams)
        self.assertEqual((found["video"]["width"], found["video"]["height"]), (1080, 1920))
        self.assertGreater(float(found["video"]["duration"]), 0)

    def test_optional_audio_matches_the_project_configuration(self) -> None:
        project = self.out / "reel"
        source = (project / "index.html").read_text()
        if "audio" in self.expected_streams:
            self.assertIn('src="assets/sfx/my-chime.wav"', source)
            self.assertTrue((project / "assets/sfx/my-chime.wav").is_file())
        else:
            self.assertNotIn("<audio", source)
        self.assertFalse(list((project / "assets").rglob("*.mp3")))

    def test_the_slides_are_the_cover_and_one_jpeg_per_slide(self) -> None:
        slides = json.loads(self.copy.read_text())["slides"]
        names = sorted(p.name for p in self.out.glob("post-*.jpg"))
        self.assertEqual(names, [f"post-{n}.jpg" for n in range(1, len(slides) + 2)])
        for name in names:
            with self.subTest(slide=name):
                (stream,) = streams(self.out / name)
                self.assertEqual(stream["codec_name"], "mjpeg")
                self.assertEqual((stream["width"], stream["height"]), (1080, 1350))

    def test_the_caption_starts_with_the_one_of_copy_json(self) -> None:
        caption = (self.out / "caption.txt").read_text()
        self.assertTrue(caption.startswith(json.loads(self.copy.read_text())["caption"]))
        self.assertTrue(caption.endswith("\n"))


class ProjectAudioRenderTest(FirstPostRenderTest):
    expected_streams = ["audio", "video"]

    @classmethod
    def configure_audio(cls) -> None:
        test_audio.OptionalAudioTest.supply_effects(cls)

    def test_project_effects_keep_their_peak_under_the_limit(self) -> None:
        measured = media_probe.FFMPEG.loudness(self.out / "reel.mp4")
        self.assertLessEqual(measured.peak, loudness.PEAK_MAX)


if __name__ == "__main__":
    unittest.main()
