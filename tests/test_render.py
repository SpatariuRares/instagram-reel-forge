"""The render of the Engine: the pieces it redoes, the level and motion checks on the MP4 the
Renderer makes, the slides of the previous render."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelforge import compose, hyperframes, render, renderer
from reelforge.loudness import Loudness
from reelforge.media_probe import MemoryProbe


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
    """HyperFrames without its video: the MP4 is read by an in-memory probe."""

    def video(self, project: Path, target: Path) -> None:
        pass


class ReelLevelTest(unittest.TestCase):
    """render_reel acts on the reel checks: a Renderer that makes no video and an in-memory
    probe; the problems stop the render under the label of the reel."""

    def render_reel(self, probe: MemoryProbe, project: Path = Path("reel")) -> None:
        with mock.patch.dict(renderer.ADAPTERS, {"hyperframes": NoVideo}):
            render.render_reel(project, Path("reel.mp4"), "post/reel", probe)

    def test_a_reel_that_passes_does_not_stop(self) -> None:
        probe = MemoryProbe(corrected=Loudness(-15.0, -2.0))
        self.render_reel(probe)
        self.assertEqual(probe.measured, [Path("reel.mp4")])

    def test_a_reel_off_level_stops_with_the_heading_and_its_problems(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.render_reel(MemoryProbe(levels={Path("reel.mp4"): Loudness(-16.4, 2.0)}))
        self.assertEqual(
            stop.exception.code,
            "post/reel: audio off level (reelforge/loudness.py)\npeak at 2.0 dBTP, at most -1.0",
        )

    def test_the_music_track_and_the_voiceover_of_the_project_are_the_facts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "assets").mkdir()
            music = project / "assets/music.mp3"
            music.write_bytes(b"")
            probe = MemoryProbe(levels={music: Loudness(-14.0, -1.5)})
            probe.corrected = Loudness(-15.0, -2.0)
            self.render_reel(probe, project)
            self.assertEqual(probe.measured, [music])
            self.assertEqual(probe.normalized, [Path("reel.mp4")])
            music.unlink()
            (project / "assets/voice.wav").write_bytes(b"")
            probe = MemoryProbe(corrected=Loudness(-15.0, -2.0))
            self.render_reel(probe, project)
            self.assertEqual(probe.measured, [])
            self.assertEqual(probe.normalized, [Path("reel.mp4")])

    def test_with_its_plan_the_facts_come_from_the_plan_not_the_project(self) -> None:
        """A silent plan is checked as silent even if the project holds a music copy, and the
        music source of the plan is what is measured."""
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "reel"
            (project / "assets").mkdir(parents=True)
            (project / "assets/music.mp3").write_bytes(b"")
            (project / "assets/voice.wav").write_bytes(b"")
            silent = compose.ReelPlan((), (), None, None, 4)
            probe = MemoryProbe(levels={Path("reel.mp4"): Loudness(-30.0, -3.0)})
            with mock.patch.dict(renderer.ADAPTERS, {"hyperframes": NoVideo}):
                render.render_reel(project, Path("reel.mp4"), "post/reel", probe, plan=silent)
            self.assertEqual((probe.measured, probe.normalized), ([Path("reel.mp4")], []))
            track = Path(tmp) / "track.mp3"
            scored = replace(silent, music=replace(compose.MUSIC, src=str(track), seconds=4))
            probe = MemoryProbe(levels={track: Loudness(-14.0, -1.5)})
            probe.corrected = Loudness(-15.0, -2.0)
            with mock.patch.dict(renderer.ADAPTERS, {"hyperframes": NoVideo}):
                render.render_reel(project, Path("reel.mp4"), "post/reel", probe, plan=scored)
            self.assertEqual((probe.measured, probe.normalized), ([track], [Path("reel.mp4")]))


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
