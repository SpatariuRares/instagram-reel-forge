"""Lip sync of the presenter: the presenter track step reads voice.wav once and writes the
presenter track next to it (visemes and talking bob); `render` reads the track into the Scene Plan
and the HyperFrames project draws the mouth layer over the talking pose, with the bob. Without a
talking pose, a Voiceover or a track, the reel is the one of before. The step needs numpy (the
`outfit` extra): its tests are skipped without it; the render side only reads a track file."""

import importlib.util
import io
import json
import math
import os
import re
import shutil
import struct
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from unittest import mock

from reelforge import brand, cli, compose, render

from .test_voiceover import EXPLAINER, LENGTH, STARTS, write_timings

VISEMES = ("closed", "small", "open", "wide", "round", "fv")
TRACK = "presenter-track.json"
RATE = 16000
HAS_NUMPY = importlib.util.find_spec("numpy") is not None


def write_speech(target: Path) -> None:
    """voice.wav as the test speaks it: silence until 3.5 s, then a loud bright tone (1 kHz and
    4.5 kHz) until 5 s, then a quiet low tone (300 Hz) until 6.25 s, then silence until the end."""
    target.parent.mkdir(parents=True, exist_ok=True)
    samples = []
    for n in range(round(LENGTH * RATE)):
        t = n / RATE
        if 3.5 <= t < 5:
            value = 0.5 * math.sin(2 * math.pi * 1000 * t) + 0.4 * math.sin(2 * math.pi * 4500 * t)
        elif 5 <= t < 6.25:
            value = 0.12 * math.sin(2 * math.pi * 300 * t)
        else:
            value = 0.0
        samples.append(round(value * 32767))
    with wave.open(str(target), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def write_track(target: Path, visemes: list[str], bob: list[float]) -> None:
    """A presenter track as the step writes it, without numpy."""
    track = {
        "version": 1,
        "mouth": {"rate": 15, "lead": 0.03, "visemes": visemes},
        "bob": {"rate": 15, "envelope": bob},
    }
    target.write_text(json.dumps(track))


def at(events: list, seconds: float):
    """The value of a list of [time, value] events at `seconds`: the last one started."""
    value = None
    for start, current in events:
        if start <= seconds:
            value = current
    return value


class TrackTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.content, self.out = self.root / "content", self.root / "out"
        self.post = self.content / "faro"
        self.post.mkdir(parents=True)
        (self.post / "copy.json").write_text(json.dumps(EXPLAINER, ensure_ascii=False))
        self.voices = self.post / "voices"
        self.plans = []

    def talking(self) -> None:
        """The test brand pack, in a copy, with one talking pose: «spiega», 4×6 pixels, with its
        mouth patches and its fit file (each patch at 1,1 and 2×1 pixels)."""
        presenter = brand.current().presenter
        folder = self.root / "presenter"
        shutil.copytree(presenter.folder, folder)
        base = folder / "base"
        (base / "mouths/spiega").mkdir(parents=True)
        for viseme in VISEMES:
            shutil.copy(base / "spiega.png", base / f"mouths/spiega/{viseme}.png")
        box = {"x": 1, "y": 1, "w": 2, "h": 1}
        fit = {
            "pose": "spiega",
            "sheet": "mouth-sheet-spiega.png",
            "scale": 0.5,
            "match": 0.9,
            "head": {"x": 0, "y": 0, "w": 4, "h": 3},
            "mouths": {v: {"file": f"mouths/spiega/{v}.png", **box} for v in VISEMES},
        }
        (base / "mouth-fit-spiega.json").write_text(json.dumps(fit))
        talking = MappingProxyType({"base": ("spiega",)})
        pack = replace(
            brand.current(), presenter=replace(presenter, folder=folder, talking=talking)
        )
        patcher = mock.patch.object(brand, "current", lambda: pack)
        patcher.start()
        self.addCleanup(patcher.stop)

    def speak(self) -> None:
        write_speech(self.voices / "voice.wav")
        write_timings(self.voices / "timings.json", STARTS)

    def step(self) -> None:
        """The presenter track step, as the command line runs it."""
        with redirect_stdout(io.StringIO()):
            self.assertTrue(cli.run(["presenter-track", "faro"], self.content, self.out))

    def prepare(self, formats=("reel",)) -> str:
        """`fill` of the post, with the music stubbed and the Scene Plan of the reel kept; the
        page of the reel."""

        def keep(*args, **kwargs):
            self.plans.append(plan := reel_plan(*args, **kwargs))
            return plan

        reel_plan = compose.reel_plan
        with (
            mock.patch.object(render, "music", lambda *a: "assets/music.mp3"),
            mock.patch.object(compose, "reel_plan", keep),
            redirect_stdout(io.StringIO()),
        ):
            render.prepare("faro", self.content, self.out, formats=formats)
        format = formats[0]
        return (self.out / f"faro/{format}/index.html").read_text()

    def talking_presenter(self, source: str) -> dict:
        """The talking presenter of the page: its viseme and bob events and its mouth images."""
        found = re.findall(r'<div [^>]*class="presenter[^"]*"[^>]*data-talking[^>]*>', source)
        self.assertEqual(len(found), 1, found)
        attributes = dict(re.findall(r'data-(visemes|bob)="([^"]*)"', found[0]))
        return {
            name: json.loads(value.replace("&quot;", '"')) for name, value in attributes.items()
        }

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_the_track_step_then_render_draw_the_mouth_and_the_bob_of_the_talking_pose(
        self,
    ) -> None:
        self.talking()
        self.speak()
        self.step()
        source = self.prepare()
        # The Scene Plan: only the voiced scene with the talking pose has a presenter track.
        scenes = self.plans[-1].scenes
        self.assertEqual([s.presenter is not None for s in scenes], [False, True, False, False])
        track = scenes[1].presenter
        self.assertEqual(track.pose.pose, "spiega")
        self.assertEqual(at(track.visemes, 3.0), "rest")
        self.assertIn(at(track.visemes, 4.25), ("open", "wide"))
        self.assertEqual(at(track.visemes, 5.6), "small")
        self.assertEqual(at(track.bob, 3.0), 0)
        self.assertGreater(at(track.bob, 4.25), 0.5)
        # The HyperFrames project: the mouth layer over the pose, the same visemes and the bob.
        shown = self.talking_presenter(source)
        self.assertEqual(at(shown["visemes"], 3.0), "rest")
        self.assertIn(at(shown["visemes"], 4.25), ("open", "wide"))
        self.assertEqual(at(shown["visemes"], 5.6), "small")
        self.assertGreater(at(shown["bob"], 4.25), 0.5)
        for viseme in VISEMES:
            patch = f"assets/presenter/mouths/spiega/{viseme}.png"
            self.assertIn(f'data-viseme="{viseme}" src="{patch}"', source)
            self.assertTrue((self.out / "faro/reel" / patch).is_file())
        # Each patch where the fit file puts it, in fractions of the 4×6 pose.
        self.assertIn("left:25%;top:16.667%;width:50%;height:16.667%", source)

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_the_track_step_gives_the_same_track_every_time(self) -> None:
        self.speak()
        self.step()
        first = (self.voices / TRACK).read_bytes()
        self.step()
        self.assertEqual((self.voices / TRACK).read_bytes(), first)

    def test_the_track_step_stops_without_a_voiceover(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.step()
        message = str(stop.exception.code)
        self.assertIn("voice.wav", message)
        self.assertNotIn("\n", message)
        self.assertFalse((self.voices / TRACK).exists())

    def test_a_track_older_than_voice_wav_stops_render(self) -> None:
        self.talking()
        self.speak()
        write_track(self.voices / TRACK, ["rest"] * 147, [0] * 147)
        wav = self.voices / "voice.wav"
        older = wav.stat().st_mtime - 10
        os.utime(self.voices / TRACK, (older, older))
        with self.assertRaises(SystemExit) as stop:
            self.prepare()
        message = str(stop.exception.code)
        self.assertIn(TRACK, message)
        self.assertIn("reelforge presenter-track faro", message)
        self.assertNotIn("\n", message)

    def test_a_track_older_than_timings_json_stops_render(self) -> None:
        self.talking()
        self.speak()
        write_track(self.voices / TRACK, ["rest"] * 147, [0] * 147)
        newer = (self.voices / TRACK).stat().st_mtime + 10
        os.utime(self.voices / "timings.json", (newer, newer))
        with self.assertRaises(SystemExit) as stop:
            self.prepare()
        message = str(stop.exception.code)
        self.assertIn(f"{TRACK} is older than timings.json", message)
        self.assertIn("reelforge presenter-track faro", message)
        self.assertNotIn("\n", message)

    def test_in_a_scene_with_a_track_the_bob_replaces_the_hop(self) -> None:
        self.talking()
        self.speak()
        write_track(self.voices / TRACK, ["open"] * 147, [0.5] * 147)
        source = self.prepare()
        self.assertIn("const hop = (target, at) => 'talking' in target.dataset ? tl :", source)

    def test_a_voiced_post_without_a_track_renders_as_before(self) -> None:
        self.talking()
        self.speak()
        before = self.prepare()
        self.assertNotIn("data-talking", before)
        self.assertNotIn("mouths/", before)
        self.assertTrue(all(scene.presenter is None for scene in self.plans[-1].scenes))

    def test_a_track_without_talking_poses_renders_as_before(self) -> None:
        self.speak()
        before = self.prepare()
        write_track(self.voices / TRACK, ["open"] * 147, [0.5] * 147)
        self.assertEqual(self.prepare(), before)

    def test_a_track_without_a_voiceover_is_not_read(self) -> None:
        self.talking()
        self.voices.mkdir()
        write_track(self.voices / TRACK, ["open"] * 147, [0.5] * 147)
        source = self.prepare()
        self.assertNotIn("data-talking", source)

    def test_only_the_reel_moves_the_carousel_and_the_image_are_unchanged(self) -> None:
        self.talking()
        self.speak()
        before = {f: self.prepare((f,)) for f in ("carousel", "image")}
        write_track(self.voices / TRACK, ["open"] * 147, [0.5] * 147)
        for format, source in before.items():
            self.assertEqual(self.prepare((format,)), source)

    def test_a_malformed_track_stops_render_with_one_line(self) -> None:
        self.talking()
        self.speak()
        (self.voices / TRACK).write_text('{"version": 9}')
        with self.assertRaises(SystemExit) as stop:
            self.prepare()
        message = str(stop.exception.code)
        self.assertIn(TRACK, message)
        self.assertNotIn("\n", message)


if __name__ == "__main__":
    unittest.main()
