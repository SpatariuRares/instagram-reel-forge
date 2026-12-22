"""The audio level of a reel (reelforge/loudness.py): the parse of the ffmpeg measure, the
correction and the thresholds."""

import unittest
from pathlib import Path

from reelforge import compose, loudness, models, reel_checks
from reelforge.media_probe import MemoryProbe

# The tail of `ffmpeg -af ebur128=peak=true` on a reel rendered by HyperFrames.
LOG = """
[Parsed_ebur128_0 @ 0x5f] Summary:

  Integrated loudness:
    I:         -18.3 LUFS
    Threshold: -28.6 LUFS

  Loudness range:
    LRA:         5.1 LU

  True peak:
    Peak:       -4.6 dBFS
"""


class LoudnessTest(unittest.TestCase):
    def test_reads_the_summary_of_ffmpeg(self) -> None:
        self.assertEqual(loudness.parse(LOG), loudness.Loudness(-18.3, -4.6))

    def test_a_silent_file_has_no_summary(self) -> None:
        with self.assertRaises(ValueError):
            loudness.parse("Output #0, null\n")

    def test_a_quiet_reel_gets_the_missing_gain(self) -> None:
        self.assertEqual(loudness.gain(loudness.Loudness(-18.3, -4.6)), 3.3)

    def test_a_reel_already_at_level_stays_as_it_is(self) -> None:
        self.assertEqual(loudness.gain(loudness.Loudness(-15.2, -2.7)), 0.0)

    def test_level_and_peak_out_of_bounds_are_both_listed(self) -> None:
        self.assertEqual(
            loudness.problems(loudness.Loudness(-18.3, 2.0)),
            ["audio at -18.3 LUFS, outside -15.0 ± 1.0", "peak at 2.0 dBTP, at most -1.0"],
        )

    def test_a_reel_at_level_passes(self) -> None:
        self.assertEqual(loudness.problems(loudness.Loudness(-14.9, -2.7)), [])

    def test_a_target_of_the_model_moves_the_gain_and_the_bounds(self) -> None:
        self.assertEqual(loudness.gain(loudness.Loudness(-18.3, -4.6), target=-14.0), 4.3)
        self.assertEqual(loudness.problems(loudness.Loudness(-14.2, -2.7), target=-14.0), [])
        self.assertEqual(
            loudness.problems(loudness.Loudness(-15.5, -2.7), target=-14.0),
            ["audio at -15.5 LUFS, outside -14.0 ± 1.0"],
        )

    def test_without_music_only_the_peak_counts(self) -> None:
        self.assertEqual(loudness.problems(loudness.Loudness(-16.4, -3.0), music=False), [])
        self.assertEqual(
            loudness.problems(loudness.Loudness(-16.4, 2.0), music=False),
            ["peak at 2.0 dBTP, at most -1.0"],
        )


class ModelTargetTest(unittest.TestCase):
    """The reel is brought to the level its model declares (Model.loudness), -15 by default."""

    def test_a_voiced_reel_is_normalized_to_the_target_of_its_facts(self) -> None:
        reel = Path("reel.mp4")
        for target, measured, found in (
            (loudness.TARGET, loudness.Loudness(-14.2, -2.0), []),
            (-14.0, loudness.Loudness(-14.2, -2.0), []),
            (-14.0, loudness.Loudness(-15.6, -2.0), ["audio at -15.6 LUFS, outside -14.0 ± 1.0"]),
        ):
            with self.subTest(target=target, measured=measured):
                probe = MemoryProbe(corrected=measured)
                facts = reel_checks.ReelFacts(None, True, target)
                problems = reel_checks.problems(reel, facts, probe)
                self.assertEqual(probe.targets, [target])
                self.assertEqual([p for p in problems if "LUFS" in p], found)

    def test_the_facts_of_a_plan_carry_the_target_of_its_model(self) -> None:
        plan = compose.ReelPlan((), (), None, None, 3.0)
        self.assertEqual(reel_checks.facts(plan).target, loudness.TARGET)
        planned = compose.ReelPlan((), (), None, None, 3.0, loudness=-14.0)
        self.assertEqual(reel_checks.facts(planned).target, -14.0)

    def test_every_engine_model_but_the_montage_keeps_minus_15(self) -> None:
        targets = {name: model.loudness for name, model in models.ENGINE.items()}
        self.assertEqual(targets.pop("montage"), -14.0)
        self.assertEqual(set(targets.values()), {loudness.TARGET})


if __name__ == "__main__":
    unittest.main()
