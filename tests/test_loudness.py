"""The audio level of a reel (reelforge/loudness.py): the parse of the ffmpeg measure, the
correction and the thresholds."""

import unittest

from reelforge import loudness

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

    def test_without_music_only_the_peak_counts(self) -> None:
        self.assertEqual(loudness.problems(loudness.Loudness(-16.4, -3.0), music=False), [])
        self.assertEqual(
            loudness.problems(loudness.Loudness(-16.4, 2.0), music=False),
            ["peak at 2.0 dBTP, at most -1.0"],
        )
