"""The motion thresholds of a reel (see the README)."""

import unittest

from reelforge import motion

STILL, SMALL, BEAT = 0.0, 0.002, 0.05  # shares of pixels changed in a frame


def seconds(share: float, length: float) -> list[float]:
    return [share] * round(length * motion.FPS)


class MotionTest(unittest.TestCase):
    def test_a_slow_reel_lists_every_threshold_it_misses(self) -> None:
        # Like the first reel: a still cover, then a profile slide that barely moves for 5 s.
        changed = (
            seconds(BEAT, 0.5)
            + seconds(STILL, 2.5)
            + seconds(BEAT, 0.5)
            + seconds(SMALL, 5)
            + seconds(BEAT, 0.5)
            + seconds(STILL, 1.8)
            + seconds(BEAT, 0.5)
            + seconds(STILL, 2.2)
        )
        found = motion.problems(motion.measure(changed, len(changed) / motion.FPS))
        self.assertEqual(
            found,
            [
                "still from 0.5 s for 2.5 s in the first 3 s",
                "still from 9.0 s for 1.8 s, at most 1.5",
                "closing still for 2.2 s, at most 2",
                "still for 48% of the reel, at most 25%",
                "5.0 s without a beat, at most 3",
            ],
        )

    def test_a_lively_reel_passes(self) -> None:
        # A beat every 2 s, with lines lighting up in between; the closing still for 1 s.
        changed = (seconds(BEAT, 0.4) + seconds(SMALL, 1.6)) * 6 + seconds(STILL, 1)
        measured = motion.measure(changed, len(changed) / motion.FPS)
        self.assertEqual(motion.problems(measured), [])
        self.assertEqual(measured.stills, [(12.0, 13.0)])
        # The last line lighting up and the closing still: 1.6 + 1 s without beats.
        self.assertEqual(measured.quiet, 2.6)


if __name__ == "__main__":
    unittest.main()
