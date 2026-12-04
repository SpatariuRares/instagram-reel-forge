"""The checks on a rendered reel (reelforge/reel_checks.py), driven by an in-memory media probe."""

import unittest
from pathlib import Path

from reelforge import reel_checks
from reelforge.loudness import Loudness
from reelforge.media_probe import MemoryProbe
from reelforge.motion import Motion
from reelforge.reel_checks import ReelFacts

REEL = Path("reel.mp4")
MUSIC = Path("assets/music.mp3")
SILENCE = Loudness(-70.0, float("-inf"))
# A reel that moves enough: no still stretch, a beat every second.
LIVELY = Motion(10.0, [], [float(n) for n in range(10)], 1.0)
# A reel that stays still for 4 s in the middle.
SLOW = Motion(10.0, [(3.0, 7.0)], [0.0, 2.0, 8.0], 2.0)


class NoAudioTest(unittest.TestCase):
    def test_a_reel_without_an_audio_stream_skips_the_level_and_checks_the_motion(self) -> None:
        probe = MemoryProbe(audio=False, pace=SLOW)
        found = reel_checks.problems(REEL, ReelFacts(music=MUSIC, voiced=True), probe)
        self.assertEqual(
            found,
            [
                "too slow (reelforge/motion.py)",
                "still from 3.0 s for 4.0 s, at most 1.5",
                "still for 40% of the reel, at most 25%",
            ],
        )
        self.assertEqual(probe.measured, [])
        self.assertEqual(probe.normalized, [])


class LevelTest(unittest.TestCase):
    """With music or a Voiceover the reel goes to the social level; with the silent music track
    and no Voiceover only the peak of its sound effects is checked."""

    def check(self, probe: MemoryProbe, music: Path | None = MUSIC, voiced: bool = False):
        return reel_checks.problems(REEL, ReelFacts(music=music, voiced=voiced), probe)

    def test_a_reel_with_music_is_normalized_and_passes_on_level(self) -> None:
        probe = MemoryProbe(levels={MUSIC: Loudness(-14.0, -1.5)}, corrected=Loudness(-15.0, -2))
        self.assertEqual(self.check(probe), [])
        self.assertEqual(probe.normalized, [REEL])

    def test_a_reel_with_music_off_level_stops_before_the_motion(self) -> None:
        probe = MemoryProbe(
            levels={MUSIC: Loudness(-14.0, -1.5)}, corrected=Loudness(-16.4, -3.0), pace=SLOW
        )
        self.assertEqual(
            self.check(probe),
            ["audio off level (reelforge/loudness.py)", "audio at -16.4 LUFS, outside -15.0 ± 1.0"],
        )

    def test_silent_music_is_not_normalized_and_only_its_peak_counts(self) -> None:
        probe = MemoryProbe(levels={MUSIC: SILENCE, REEL: Loudness(-16.4, -3.0)})
        self.assertEqual(self.check(probe), [])
        self.assertEqual(probe.measured, [MUSIC, REEL])
        self.assertEqual(probe.normalized, [])

    def test_silent_music_over_the_peak_stops(self) -> None:
        probe = MemoryProbe(levels={MUSIC: SILENCE, REEL: Loudness(-16.4, 2.0)})
        self.assertEqual(
            self.check(probe),
            ["audio off level (reelforge/loudness.py)", "peak at 2.0 dBTP, at most -1.0"],
        )

    def test_no_music_track_counts_as_silent_without_measuring_it(self) -> None:
        probe = MemoryProbe(levels={REEL: Loudness(-16.4, -3.0)})
        self.assertEqual(self.check(probe, music=None), [])
        self.assertEqual(probe.measured, [REEL])

    def test_a_voiced_reel_is_normalized_even_with_the_silent_music(self) -> None:
        probe = MemoryProbe(levels={MUSIC: SILENCE}, corrected=Loudness(-18.0, -3.0))
        self.assertEqual(
            self.check(probe, voiced=True),
            ["audio off level (reelforge/loudness.py)", "audio at -18.0 LUFS, outside -15.0 ± 1.0"],
        )
        self.assertEqual(probe.measured, [])
        self.assertEqual(probe.normalized, [REEL])


class MotionTest(unittest.TestCase):
    def test_a_reel_on_level_that_moves_passes(self) -> None:
        probe = MemoryProbe(corrected=Loudness(-15.0, -2.0), pace=LIVELY)
        self.assertEqual(reel_checks.problems(REEL, ReelFacts(MUSIC, True), probe), [])

    def test_a_reel_on_level_but_slow_stops(self) -> None:
        probe = MemoryProbe(corrected=Loudness(-15.0, -2.0), pace=SLOW)
        found = reel_checks.problems(REEL, ReelFacts(MUSIC, True), probe)
        self.assertEqual(found[0], "too slow (reelforge/motion.py)")


if __name__ == "__main__":
    unittest.main()
