"""Pose changes of the talking presenter: the presenter track step builds a pose track (changes
every 2-4 seconds on a word start, from the optional word timings of timings.json, evenly spaced
without them, among the talking poses of the post's outfit, never the cover and closing poses);
`render` carries it in the Scene Plan and the HyperFrames project switches the pose and its mouth
patches at those times. Without pose changes the reel is the one of the lip sync alone. The step
needs numpy (the `outfit` extra): its tests are skipped without it; the render side only reads a
track file."""

import importlib.util
import io
import json
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from types import MappingProxyType
from unittest import mock

from reelforge import brand, cli, compose, pose_track, render, renderer

from .test_renderer import FakeRenderer
from .test_voiceover import EXPLAINER, write_wav

VISEMES = ("closed", "small", "open", "wide", "round", "fv")
TRACK = "presenter-track.json"
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
# The voiceover of the tests: the cover until 1 s, the first point (spiega) until 9 s, the second
# (indica) until 14 s, the end of voice.wav.
STARTS = (0, 1.0, 9.0)
LENGTH = 14.0
# The words of the second and third block, where each starts, in seconds of voice.wav.
WORDS = (1.2, 1.9, 2.6, 3.1, 3.7, 4.4, 5.0, 5.8, 6.3, 7.1, 7.9, 8.6)
LATER = (9.2, 9.9, 10.8, 11.4, 12.1, 12.9, 13.5)
# The talking poses of the base outfit: three of the explainer and the cover pose.
TALKING = ("spiega", "indica", "pensa", "ciao")


def write_timings(target: Path, words: bool) -> None:
    """timings.json of the three blocks, with the words of each block if `words`."""
    ends = [*(start - 0.3 for start in STARTS[1:]), LENGTH - 0.3]
    spoken = [(), WORDS, LATER]
    blocks = []
    for n, (start, end, said) in enumerate(zip(STARTS, ends, spoken, strict=True), start=1):
        block = {"n": n, "text": f"Frase {n}.", "start": start, "end": round(end, 3)}
        if words:
            block["words"] = [
                {"word": f"w{i}", "start": at, "end": round(at + 0.4, 3)}
                for i, at in enumerate(said)
            ]
        blocks.append(block)
    target.write_text(json.dumps(blocks, ensure_ascii=False, indent=1))


def write_track(target: Path, poses: list | None) -> None:
    """A presenter track as the step writes it, without numpy; without the `poses` key when
    `poses` is None (a track of the lip sync alone)."""
    frames = round(LENGTH * 15)
    track = {
        "version": 1,
        "mouth": {"rate": 15, "lead": 0.03, "visemes": ["open"] * frames},
        "bob": {"rate": 15, "envelope": [0.5] * frames},
    }
    if poses is not None:
        track["poses"] = poses
    target.write_text(json.dumps(track))


class PoseTrackTest(unittest.TestCase):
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

    def talking(self, poses: tuple[str, ...] = TALKING) -> None:
        """The test brand pack, in a copy, with talking poses: each with its mouth patches and
        its fit file (each patch at 1,1 and 2×1 pixels of the 4×6 pose)."""
        presenter = brand.current().presenter
        folder = self.root / "presenter"
        shutil.copytree(presenter.folder, folder)
        base = folder / "base"
        box = {"x": 1, "y": 1, "w": 2, "h": 1}
        for pose in poses:
            (base / f"mouths/{pose}").mkdir(parents=True)
            for viseme in VISEMES:
                shutil.copy(base / f"{pose}.png", base / f"mouths/{pose}/{viseme}.png")
            fit = {
                "pose": pose,
                "mouths": {v: {"file": f"mouths/{pose}/{v}.png", **box} for v in VISEMES},
            }
            (base / f"mouth-fit-{pose}.json").write_text(json.dumps(fit))
        talking = MappingProxyType({"base": poses})
        pack = replace(
            brand.current(), presenter=replace(presenter, folder=folder, talking=talking)
        )
        patcher = mock.patch.object(brand, "current", lambda: pack)
        patcher.start()
        self.addCleanup(patcher.stop)

    def speak(self, words: bool = True) -> None:
        write_wav(self.voices / "voice.wav", LENGTH)
        write_timings(self.voices / "timings.json", words)

    def step(self) -> list:
        """The presenter track step, as the command line runs it; the pose track it wrote."""
        with redirect_stdout(io.StringIO()):
            self.assertTrue(cli.run(["presenter-track", "faro"], self.content, self.out))
        return json.loads((self.voices / TRACK).read_text())["poses"]

    def prepare(self) -> str:
        """`fill` of the reel, with the music stubbed and the Scene Plan kept; its page."""

        def keep(*args, **kwargs):
            self.plans.append(plan := reel_plan(*args, **kwargs))
            return plan

        reel_plan = compose.reel_plan
        with (
            mock.patch.object(render, "music", lambda *a: "assets/music.mp3"),
            mock.patch.object(compose, "reel_plan", keep),
            redirect_stdout(io.StringIO()),
        ):
            render.prepare("faro", self.content, self.out, formats=("reel",))
        return (self.out / "faro/reel/index.html").read_text()

    def changes(self, scene: int) -> list:
        """The pose changes of a scene of the last Scene Plan, as [time, pose]."""
        track = self.plans[-1].scenes[scene].presenter
        return [[at, pose.pose] for at, pose in track.poses] if track else []

    def shown_poses(self, source: str) -> list:
        """The pose changes the page gives each talking presenter, scene by scene."""
        found = re.findall(r'data-poses="([^"]*)"', source)
        return [json.loads(value.replace("&quot;", '"')) for value in found]

    def test_render_switches_the_pose_and_its_mouths_at_the_changes_of_the_track(self) -> None:
        self.talking()
        self.speak()
        write_track(self.voices / TRACK, [[3.5, "indica"], [6.1, "pensa"], [11.3, "spiega"]])
        source = self.prepare()
        # The Scene Plan: each change in its scene, the cover and the closing without any.
        self.assertEqual(self.changes(1), [[3.5, "indica"], [6.1, "pensa"]])
        self.assertEqual(self.changes(2), [[11.3, "spiega"]])
        self.assertEqual([self.changes(0), self.changes(3)], [[], []])
        # The page: each talking presenter with its changes and the poses it switches to, each
        # with its own mouth patches, over the pose it starts in.
        self.assertEqual(
            self.shown_poses(source), [[[3.5, "indica"], [6.1, "pensa"]], [[11.3, "spiega"]]]
        )
        for pose in ("indica", "pensa"):
            self.assertIn(
                f'<div class="pose pose--swap" data-pose="{pose}">'
                f'<img src="assets/presenter/{pose}.png" alt="">',
                source,
            )
            patch = f"assets/presenter/mouths/{pose}/open.png"
            self.assertIn(f'data-viseme="open" src="{patch}"', source)
            self.assertTrue((self.out / "faro/reel" / patch).is_file())
            self.assertTrue((self.out / "faro/reel/assets/presenter" / f"{pose}.png").is_file())
        self.assertIn('<div class="pose" data-pose="spiega">', source)
        # The script of the switch, with its pop.
        self.assertIn("querySelectorAll('.presenter[data-poses]')", source)

    def test_fill_hands_the_renderer_a_reel_plan_with_the_talking_scenes(self) -> None:
        # The fake Renderer gets the reel Scene Plan: the Presenter track rides on the Voiceover.
        self.talking()
        self.speak()
        write_track(self.voices / TRACK, [[3.5, "indica"], [6.1, "pensa"]])
        FakeRenderer.calls = []
        with (
            mock.patch.dict(renderer.ADAPTERS, {"hyperframes": FakeRenderer}),
            mock.patch.object(render, "music", lambda *a: None),
            redirect_stdout(io.StringIO()),
        ):
            render.prepare("faro", self.content, self.out, formats=("reel",))
        ((format, _, plan),) = FakeRenderer.calls
        self.assertEqual(format, "reel")
        talking = [scene.presenter is not None for scene in plan.scenes]
        self.assertEqual(talking, [False, True, True, False])
        changes = [[at, pose.pose] for at, pose in plan.scenes[1].presenter.poses]
        self.assertEqual(changes, [[3.5, "indica"], [6.1, "pensa"]])

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_with_word_timings_the_pose_changes_land_on_word_starts_2_to_4_seconds_apart(
        self,
    ) -> None:
        self.talking()
        self.speak(words=True)
        poses = self.step()
        self.assertTrue(poses)
        scenes = {1: ("spiega", 1.0, 9.0), 2: ("indica", 9.0, 14.0)}
        starts = {round(at - 0.1, 2) for at in (*WORDS, *LATER)}
        for _, (own, start, end) in scenes.items():
            inside = [[at, pose] for at, pose in poses if start < at < end]
            self.assertTrue(inside, (own, poses))
            times = [start, *(at for at, _ in inside), end]
            for before, after in pairwise(times):
                self.assertGreaterEqual(round(after - before, 2), 2, times)
            for before, after in pairwise(times[:-1]):
                self.assertLessEqual(round(after - before, 2), 4, times)
            names = [own, *(pose for _, pose in inside)]
            for at, pose in inside:
                self.assertIn(at, starts)
                self.assertIn(pose, ("spiega", "indica", "pensa"))
            self.assertTrue(all(a != b for a, b in pairwise(names)), names)
        self.assertFalse([at for at, _ in poses if at < 1.0])
        # render switches her at those very times.
        self.prepare()
        self.assertEqual(self.changes(1) + self.changes(2), poses)

    def test_a_stretch_without_words_still_changes_pose_every_2_to_4_seconds(self) -> None:
        self.talking()
        self.speak(words=True)
        # The second block says two words, at 1.2 s and 7.1 s: six seconds without a word.
        timings = self.voices / "timings.json"
        blocks = json.loads(timings.read_text())
        blocks[1]["words"] = [
            {"word": w, "start": at, "end": at + 0.4} for w, at in (("a", 1.2), ("b", 7.1))
        ]
        timings.write_text(json.dumps(blocks))
        poses = pose_track.poses("faro", self.content)
        inside = [at for at, _ in poses if 1.0 < at < 9.0]
        times = [1.0, *inside]
        for before, after in pairwise(times):
            self.assertGreaterEqual(round(after - before, 2), 2, times)
            self.assertLessEqual(round(after - before, 2), 4, times)
        # The word that comes after the stretch still gets its change, 0.1 s before it.
        self.assertIn(7.0, inside)

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_without_word_timings_the_pose_changes_are_evenly_spaced(self) -> None:
        self.talking()
        self.speak(words=False)
        poses = self.step()
        self.assertEqual([at for at, _ in poses], [3.67, 6.33, 11.5])
        self.assertTrue(all(pose in ("spiega", "indica", "pensa") for _, pose in poses))

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_the_track_step_gives_the_same_pose_track_every_time(self) -> None:
        self.talking()
        self.speak(words=True)
        first = self.step()
        before = (self.voices / TRACK).read_bytes()
        self.assertEqual(self.step(), first)
        self.assertEqual((self.voices / TRACK).read_bytes(), before)

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_without_other_talking_poses_the_pose_track_is_empty(self) -> None:
        self.speak(words=True)
        self.assertEqual(self.step(), [])
        self.talking(("spiega", "ciao"))
        self.assertEqual(self.step(), [])

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_malformed_word_timings_stop_the_step_with_one_line(self) -> None:
        self.talking()
        self.speak(words=True)
        timings = self.voices / "timings.json"
        blocks = json.loads(timings.read_text())
        blocks[1]["words"] = [{"word": "luce", "start": "uno"}]
        timings.write_text(json.dumps(blocks))
        with self.assertRaises(SystemExit) as stop:
            self.step()
        message = str(stop.exception.code)
        self.assertIn("timings.json: block 2", message)
        self.assertNotIn("\n", message)

    def test_without_pose_changes_the_reel_is_the_one_of_the_lip_sync(self) -> None:
        self.talking()
        self.speak()
        write_track(self.voices / TRACK, None)
        before = self.prepare()
        self.assertIn("data-talking", before)
        write_track(self.voices / TRACK, [])
        self.assertEqual(self.prepare(), before)
        for absent in ("data-poses", "pose--swap", ".presenter[data-poses]", 'class="pop"'):
            self.assertNotIn(absent, before)

    def test_changes_to_the_cover_and_closing_poses_or_to_still_poses_are_not_drawn(self) -> None:
        self.talking()
        self.speak()
        # ciao (greet) is a talking pose but the cover's; presenta has no mouths.
        write_track(self.voices / TRACK, [[3.5, "ciao"], [5.0, "presenta"], [6.1, "spiega"]])
        before = self.prepare()
        self.assertEqual([self.changes(n) for n in range(4)], [[], [], [], []])
        write_track(self.voices / TRACK, None)
        self.assertEqual(self.prepare(), before)

    def test_word_timings_in_timings_json_are_accepted_and_change_nothing_alone(self) -> None:
        self.talking()
        self.speak(words=False)
        before = self.prepare()
        self.speak(words=True)
        self.assertEqual(self.prepare(), before)

    def test_a_malformed_pose_track_stops_render_with_one_line(self) -> None:
        self.talking()
        self.speak()
        for poses in ([[6.1, "pensa"], [3.5, "indica"]], [[3.5]], [[3.5, 7]], "indica"):
            with self.subTest(poses=poses):
                write_track(self.voices / TRACK, poses)
                with self.assertRaises(SystemExit) as stop:
                    self.prepare()
                message = str(stop.exception.code)
                self.assertIn("is not a presenter track", message)
                self.assertNotIn("\n", message)

    def test_render_dresses_the_poses_she_switches_to(self) -> None:
        self.talking()
        self.speak()
        (brand.current().presenter.folder / "base/pensa.png").unlink()
        write_track(self.voices / TRACK, [[3.5, "pensa"]])
        with self.assertRaises(SystemExit) as stop:
            self.prepare()
        message = str(stop.exception.code)
        self.assertIn("without the poses pensa", message)
        self.assertNotIn("\n", message)


if __name__ == "__main__":
    unittest.main()
