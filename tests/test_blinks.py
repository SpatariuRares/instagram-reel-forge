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

from reelforge import cli

from . import test_presenter_track as lips
from .test_presenter_track import HAS_NUMPY, TRACK, write_track
from .test_voiceover import LENGTH, STARTS

# The blinks of the track step, as the presenter track of #82 draws them.
FIRST, SHORTEST, LONGEST, DURATION, AWAY = 1.9, 2.7, 4.9, 0.11, 0.3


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
        self.assertEqual(times[0], FIRST)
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

    def test_a_talking_pose_with_eyelids_blinks_in_the_scene_plan_and_the_page(self) -> None:
        self.with_eyelids()
        self.speak()
        write_blinking_track(self.voices / TRACK, [1.9, 3.0, 5.0, 6.5])
        source = self.prepare()
        # The Scene Plan: the scene of «spiega» (2.5 s to 6.25 s) blinks at its own times.
        scenes = self.plans[-1].scenes
        blink = scenes[1].presenter.blink
        self.assertEqual(blink.times, (3.0, 5.0))
        self.assertEqual(blink.duration, DURATION)
        self.assertEqual(blink.eyelids.src, "assets/presenter/eyelids/spiega.png")
        self.assertEqual((blink.eyelids.x, blink.eyelids.y), (1, 0))
        # The HyperFrames project: the eyelid patch over the pose and the blinks in its data.
        found = re.findall(r'<div [^>]*class="presenter[^"]*"[^>]*data-talking[^>]*>', source)
        self.assertEqual(len(found), 1, found)
        self.assertIn('data-blinks="[3.0,5.0]" data-blink="0.11"', found[0])
        self.assertIn(
            '<div class="eyelids"><img src="assets/presenter/eyelids/spiega.png"'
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


if __name__ == "__main__":
    unittest.main()
