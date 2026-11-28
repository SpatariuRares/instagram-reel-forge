"""The render of the Engine: the pieces it redoes, the level and motion checks on the MP4 the
Renderer makes, the slides of the previous render."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import hyperframes, render, renderer
from reelforge.loudness import Loudness


class PartsTest(unittest.TestCase):
    def test_only_the_caption_rewrites_the_caption_and_leaves_the_rest(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(render, "composed", lambda *a: {"caption": "Nuova"}),
            mock.patch.object(hyperframes.subprocess, "run", lambda *a, **k: self.fail(a)),
        ):
            folder = Path(tmp) / "00000000001"
            folder.mkdir()
            for name in ("post-1.jpg", "reel.mp4", "caption.txt"):
                (folder / name).write_text("prima")
            render.render("00000000001", Path(tmp), Path(tmp), [render.CAPTION])
            self.assertEqual((folder / "caption.txt").read_text(), "Nuova\n")
            self.assertEqual((folder / "reel.mp4").read_text(), "prima")
            self.assertEqual((folder / "post-1.jpg").read_text(), "prima")


class NoVideo(hyperframes.HyperFrames):
    """HyperFrames without its video: the MP4 is measured by the stubs."""

    def video(self, project: Path, target: Path) -> None:
        pass


class ReelLevelTest(unittest.TestCase):
    """The level after the render: with music the reel goes to the social level, without music
    (the silent track of assets.music) only the peak of its sound effects is checked."""

    def render_reel(
        self, silent: bool, measured: Loudness, project: Path = Path("reel")
    ) -> list[str]:
        """render_reel with a Renderer that makes no video, ffmpeg and the motion check stubbed;
        the normalizations."""
        normalized = []

        def normalize(target: Path) -> Loudness:
            normalized.append(target)
            return measured

        with (
            mock.patch.dict(renderer.ADAPTERS, {"hyperframes": NoVideo}),
            mock.patch.object(render, "has_audio", lambda _: True),
            mock.patch.object(render.loudness, "silent", lambda _: silent),
            mock.patch.object(render.loudness, "measure", lambda _: measured),
            mock.patch.object(render.loudness, "normalize", normalize),
            mock.patch.object(render.motion, "motion", lambda _: None),
            mock.patch.object(render.motion, "problems", lambda _: []),
        ):
            render.render_reel(project, Path("reel.mp4"), "post/reel")
        return normalized

    def test_a_silent_reel_is_not_normalized_and_passes_under_the_peak(self) -> None:
        self.assertEqual(self.render_reel(True, Loudness(-16.4, -3.0)), [])

    def test_a_silent_reel_over_the_peak_stops(self) -> None:
        with self.assertRaisesRegex(SystemExit, "peak at 2.0 dBTP"):
            self.render_reel(True, Loudness(-16.4, 2.0))

    def test_a_reel_with_music_is_normalized_and_stops_off_level(self) -> None:
        self.assertEqual(self.render_reel(False, Loudness(-15.0, -2.0)), [Path("reel.mp4")])
        with self.assertRaisesRegex(SystemExit, "audio at -16.4 LUFS"):
            self.render_reel(False, Loudness(-16.4, -3.0))

    def test_a_reel_with_a_voiceover_is_normalized_even_with_the_silent_music(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "assets").mkdir()
            (project / "assets/voice.wav").write_bytes(b"")
            normalized = self.render_reel(True, Loudness(-15.0, -2.0), project)
            self.assertEqual(normalized, [Path("reel.mp4")])
            with self.assertRaisesRegex(SystemExit, "audio at -18.0 LUFS"):
                self.render_reel(True, Loudness(-18.0, -3.0), project)


class ClearSlidesTest(unittest.TestCase):
    def test_the_slides_of_the_previous_render_go_and_the_rest_stays(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("post-1.jpg", "post-10.jpg", "reel.mp4", "caption.txt"):
                (folder / name).write_text("")
            render.clear_slides(folder)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["caption.txt", "reel.mp4"])


if __name__ == "__main__":
    unittest.main()
