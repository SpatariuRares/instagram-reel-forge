"""Blinks of the presenter: the presenter track step adds blink times to the presenter track, at
irregular intervals drawn from a seed taken from the post, never next to the start of a scene;
`render` carries them into the Scene Plan and the HyperFrames project draws the eyelid patch over
the talking poses that have one (`reelforge eyelids`). A talking pose without eyelids does not
blink and is otherwise unchanged. The step needs numpy (the `outfit` extra): its tests are skipped
without it; the render side only reads a track file."""

import io
import json
import re
import shutil
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from reelforge import blinks, cli, presenter_track

from . import test_pose_track as posing
from . import test_presenter_track as lips
from .test_presenter_track import HAS_NUMPY, TRACK, write_track
from .test_voiceover import LENGTH, STARTS

# The blinks of the track step, as the presenter track of #82 draws them: the first between
# EARLIEST and LATEST.
EARLIEST, LATEST, SHORTEST, LONGEST, DURATION, AWAY = 1.5, 2.5, 2.7, 4.9, 0.11, 0.3


def write_blinking_track(target, times: list[float]) -> None:
    """A presenter track with the mouth always open and the blinks at `times`."""
    write_track(target, ["open"] * 147, [0.5] * 147)
    track = json.loads(target.read_text())
    track["blink"] = {"duration": DURATION, "times": times}
    target.write_text(json.dumps(track))


class BlinkTest(unittest.TestCase):
    setUp = lips.TrackTest.setUp
    talking = lips.TrackTest.talking
    speak = lips.TrackTest.speak
    step = lips.TrackTest.step
    prepare = lips.TrackTest.prepare

    def with_eyelids(self) -> None:
        """The talking pose «spiega» of the test brand pack with its eyelid patch, at 1,0 and
        2×1 pixels of the 4×6 pose, in its fit file."""
        self.talking()
        base = self.root / "presenter/base"
        (base / "eyelids").mkdir()
        shutil.copy(base / "spiega.png", base / "eyelids/spiega.png")
        fit = json.loads((base / "mouth-fit-spiega.json").read_text())
        fit["eyelids"] = {
            "file": "eyelids/spiega.png",
            "sheet": "eyelid-sheet-spiega.png",
            "scale": 0.5,
            "match": 0.9,
            "x": 1,
            "y": 0,
            "w": 2,
            "h": 1,
        }
        (base / "mouth-fit-spiega.json").write_text(json.dumps(fit))

    def blinks(self) -> dict:
        return json.loads((self.voices / TRACK).read_text())["blink"]

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_the_track_step_adds_blinks_at_natural_intervals_away_from_the_scene_starts(
        self,
    ) -> None:
        self.speak()
        self.step()
        blink = self.blinks()
        self.assertEqual(blink["duration"], DURATION)
        times = blink["times"]
        self.assertTrue(EARLIEST <= times[0] <= LATEST, times[0])
        self.assertEqual(times, sorted(times))
        for before, after in zip(times, times[1:], strict=False):
            self.assertGreaterEqual(round(after - before, 2), SHORTEST)
        for time in times:
            self.assertLess(time, LENGTH - 0.5)
            for start in STARTS:
                self.assertGreater(abs(time - start), AWAY, (time, start))
                self.assertGreater(abs(time + DURATION - start), AWAY, (time, start))

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_the_blinks_come_from_the_post_same_post_same_blinks(self) -> None:
        self.speak()
        self.step()
        first = self.blinks()
        self.step()
        self.assertEqual(self.blinks(), first)
        # Another post with the same Voiceover blinks at other times.
        shutil.copytree(self.post, self.content / "sole")
        self.post, self.voices = self.content / "sole", self.content / "sole/voices"
        with redirect_stdout(io.StringIO()):
            self.assertTrue(cli.run(["presenter-track", "sole"], self.content, self.out))
        self.assertNotEqual(self.blinks()["times"], first["times"])

    def test_the_first_blink_is_drawn_from_the_post_too(self) -> None:
        firsts = {seed: blinks.track(seed, 20.0, ())["times"][0] for seed in ("faro", "sole")}
        firsts |= {f"post-{n}": blinks.track(f"post-{n}", 20.0, ())["times"][0] for n in range(8)}
        for seed, first in firsts.items():
            self.assertTrue(EARLIEST <= first <= LATEST, (seed, first))
            self.assertEqual(blinks.track(seed, 20.0, ())["times"][0], first)
        self.assertGreater(len(set(firsts.values())), 1, firsts)

    def test_a_talking_pose_with_eyelids_blinks_in_the_scene_plan_and_the_page(self) -> None:
        self.with_eyelids()
        self.speak()
        write_blinking_track(self.voices / TRACK, [1.9, 3.0, 5.0, 6.5])
        source = self.prepare()
        # The Scene Plan: the scene of «spiega» (2.5 s to 6.25 s) blinks at its own times.
        scenes = self.plans[-1].scenes
        blink = scenes[1].presenter.blink
        self.assertEqual(blink.times, ((3.0, "spiega"), (5.0, "spiega")))
        self.assertEqual(blink.duration, DURATION)
        [(pose, eyelids)] = blink.eyelids
        self.assertEqual(pose, "spiega")
        # The patch sources of the plan are absolute; the Renderer stages them in its project.
        outfit = (self.root / "presenter/base").resolve()
        self.assertTrue(Path(eyelids.src).is_absolute(), eyelids.src)
        self.assertEqual(Path(eyelids.src).resolve(), outfit / "eyelids/spiega.png")
        for _, mouth in scenes[1].presenter.pose.mouths:
            self.assertTrue(Path(mouth.src).is_absolute(), mouth.src)
            self.assertIn(outfit, Path(mouth.src).resolve().parents)
        self.assertEqual((eyelids.x, eyelids.y), (1, 0))
        # The HyperFrames project: the eyelid patch over the pose and the blinks in its data.
        found = re.findall(r'<div [^>]*class="presenter[^"]*"[^>]*data-talking[^>]*>', source)
        self.assertEqual(len(found), 1, found)
        self.assertIn(
            'data-blinks="[[3.0,&quot;spiega&quot;],[5.0,&quot;spiega&quot;]]" data-blink="0.11"',
            found[0],
        )
        self.assertIn(
            '<div class="eyelids" data-pose="spiega"><img src="assets/presenter/eyelids/spiega.png"'
            ' style="left:25%;top:0%;width:50%;height:16.667%" alt=""></div>',
            source,
        )
        self.assertTrue((self.out / "faro/reel/assets/presenter/eyelids/spiega.png").is_file())
        self.assertIn(".presenter .eyelids", source)
        self.assertIn("presenter[data-blinks]", source)

    def test_a_talking_pose_without_eyelids_does_not_blink_and_is_unchanged(self) -> None:
        self.talking()
        self.speak()
        write_track(self.voices / TRACK, ["open"] * 147, [0.5] * 147)
        before = self.prepare()
        write_blinking_track(self.voices / TRACK, [1.9, 3.0, 5.0, 6.5])
        source = self.prepare()
        self.assertIsNone(self.plans[-1].scenes[1].presenter.blink)
        self.assertEqual(source, before)
        self.assertNotIn("eyelids", source)
        self.assertNotIn("data-blinks", source)

    def test_eyelids_without_blinks_in_the_track_do_not_blink(self) -> None:
        self.with_eyelids()
        self.speak()
        write_track(self.voices / TRACK, ["open"] * 147, [0.5] * 147)
        source = self.prepare()
        self.assertIsNone(self.plans[-1].scenes[1].presenter.blink)
        self.assertNotIn("data-blinks", source)

    def test_a_malformed_blink_stops_render_with_one_line(self) -> None:
        self.with_eyelids()
        self.speak()
        write_track(self.voices / TRACK, ["open"] * 147, [0.5] * 147)
        track = json.loads((self.voices / TRACK).read_text())
        track["blink"] = {"duration": "breve", "times": [3]}
        (self.voices / TRACK).write_text(json.dumps(track))
        with self.assertRaises(SystemExit) as stop:
            self.prepare()
        message = str(stop.exception.code)
        self.assertIn(TRACK, message)
        self.assertNotIn("\n", message)


def give_eyelids(base, pose: str) -> None:
    """The eyelid patch of `pose` in the outfit folder `base`, at 1,0 and 2×1 pixels of the 4×6
    pose, added to its fit file."""
    (base / "eyelids").mkdir(exist_ok=True)
    shutil.copy(base / f"{pose}.png", base / f"eyelids/{pose}.png")
    fit = json.loads((base / f"mouth-fit-{pose}.json").read_text())
    box = {"x": 1, "y": 0, "w": 2, "h": 1}
    fit["eyelids"] = {"file": f"eyelids/{pose}.png", **box}
    (base / f"mouth-fit-{pose}.json").write_text(json.dumps(fit))


class OnChangeTest(unittest.TestCase):
    """The one rule both the track step and each scene follow: a blink that starts or ends within
    blinks.AWAY of a moment where the presenter changes falls on that change."""

    def test_a_blink_falls_on_a_change_when_it_starts_or_ends_near_it(self) -> None:
        self.assertTrue(presenter_track.on_change(2.0, 0.25, 2.5))  # ends 0.25 s before it
        self.assertTrue(presenter_track.on_change(2.0, 0.25, 1.75))  # starts 0.25 s after it
        self.assertFalse(presenter_track.on_change(2.0, 0.25, 3.0))
        self.assertFalse(presenter_track.on_change(2.0, 0.25, 1.5))

    def test_the_track_moves_a_blink_off_a_change_by_the_same_rule(self) -> None:
        # A change 0.25 s after the first blink of this seed: the blink moves to just after it.
        free = blinks.track("seed", 10, ())["times"]
        near = round(free[0] + 0.25, 2)
        moved = blinks.track("seed", 10, (near,))["times"]
        self.assertTrue(presenter_track.on_change(free[0], blinks.DURATION, near))
        self.assertEqual(moved[0], round(near + blinks.AWAY + 0.01, 2))


class PoseBlinkTest(unittest.TestCase):
    """Blinks with the pose changes of the pose track: each pose she switches to blinks with its
    own eyelids, if it has them."""

    setUp = posing.PoseTrackTest.setUp
    talking = posing.PoseTrackTest.talking
    speak = posing.PoseTrackTest.speak
    step = posing.PoseTrackTest.step
    prepare = posing.PoseTrackTest.prepare

    @unittest.skipUnless(HAS_NUMPY, "the presenter track step needs numpy (the outfit extra)")
    def test_the_blinks_stay_away_from_the_pose_changes(self) -> None:
        self.talking()
        self.speak(words=True)
        poses = self.step()
        self.assertTrue(poses)
        times = json.loads((self.voices / TRACK).read_text())["blink"]["times"]
        self.assertTrue(times)
        for time in times:
            for at, _ in poses:
                self.assertGreater(abs(time - at), AWAY, (time, at))
                self.assertGreater(abs(time + DURATION - at), AWAY, (time, at))

    def test_each_pose_blinks_with_its_own_eyelids_and_a_pose_without_them_does_not(self) -> None:
        self.talking()
        base = self.root / "presenter/base"
        give_eyelids(base, "spiega")
        give_eyelids(base, "pensa")
        self.speak()
        # The first point (spiega, 1 s to 9 s) switches to indica at 3.5 s and to pensa at 6.1 s;
        # the second (indica, 9 s to 14 s) has no eyelids.
        posing.write_track(self.voices / TRACK, [[3.5, "indica"], [6.1, "pensa"]])
        track = json.loads((self.voices / TRACK).read_text())
        track["blink"] = {"duration": DURATION, "times": [2.0, 4.5, 7.0, 11.0]}
        (self.voices / TRACK).write_text(json.dumps(track))
        source = self.prepare()
        scenes = self.plans[-1].scenes
        blink = scenes[1].presenter.blink
        self.assertEqual(blink.times, ((2.0, "spiega"), (7.0, "pensa")))
        self.assertEqual([pose for pose, _ in blink.eyelids], ["spiega", "pensa"])
        self.assertIsNone(scenes[2].presenter.blink)
        # The page: an eyelid layer in the pose she starts in and in the pose she switches to,
        # none in indica; the blinks with the pose each one shows.
        self.assertIn(
            '<div class="pose" data-pose="spiega"><img data-hf-id="hf-bhvj"'
            ' src="assets/presenter/spiega.png" alt=""><div class="eyelids" data-pose="spiega">',
            source,
        )
        self.assertIn(
            '<div class="pose pose--swap" data-pose="pensa">'
            '<img src="assets/presenter/pensa.png" alt=""><div class="eyelids" data-pose="pensa">',
            source,
        )
        self.assertNotIn('class="eyelids" data-pose="indica"', source)
        self.assertEqual(source.count('class="eyelids"'), 2)
        self.assertIn('data-blinks="[[2.0,&quot;spiega&quot;],[7.0,&quot;pensa&quot;]]"', source)
        self.assertIn(".eyelids[data-pose=", source)


class SceneTalkingDataTest(unittest.TestCase):
    """The talking data the Presenter track gives one reel scene: its rules hold there, without
    the Scene Plan composer."""

    setUp = posing.PoseTrackTest.setUp
    talking = posing.PoseTrackTest.talking

    def track(self, poses: tuple, blinks: tuple = ()) -> presenter_track.Track:
        frames = round(LENGTH * 15)
        return presenter_track.Track(
            15, 0.03, ("open",) * frames, 15, (0.5,) * frames, DURATION, blinks, poses
        )

    def scene(self, pose: str, track: presenter_track.Track):
        """The talking data of a scene in `pose` from 1 s to 9 s."""
        return presenter_track.talking_scene({}, {"pose": pose}, 1.0, 8.0, track)

    def test_the_cover_and_closing_poses_are_fixed(self) -> None:
        self.talking()
        track = self.track(((3.5, "indica"), (5.0, "ciao"), (6.1, "pensa")))
        # A talking scene never switches to the cover pose (ciao)…
        changes = [(at, pose.pose) for at, pose in self.scene("spiega", track).poses]
        self.assertEqual(changes, [(3.5, "indica"), (6.1, "pensa")])
        # …and a scene in the cover pose keeps it.
        self.assertEqual(self.scene("ciao", track).poses, ())

    def test_no_blink_falls_on_a_pose_change(self) -> None:
        self.talking()
        base = self.root / "presenter/base"
        give_eyelids(base, "spiega")
        give_eyelids(base, "indica")
        # A blink 0.2 s before the change to indica, one 0.1 s after it, one far from it.
        track = self.track(((3.5, "indica"),), (2.0, 3.3, 3.6, 6.0))
        blink = self.scene("spiega", track).blink
        self.assertEqual(blink.times, ((2.0, "spiega"), (6.0, "indica")))


if __name__ == "__main__":
    unittest.main()
