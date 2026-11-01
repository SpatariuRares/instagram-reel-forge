"""Il livello dell'audio di un reel (auxio_social/loudness.py): misura e correzione."""

import unittest

from auxio_social import loudness

# La coda di `ffmpeg -af ebur128=peak=true` su un reel reso da HyperFrames.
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
            ["audio a -18.3 LUFS, fuori da -15.0 ± 1.0", "picco a 2.0 dBTP, al più -1.0"],
        )

    def test_a_reel_at_level_passes(self) -> None:
        self.assertEqual(loudness.problems(loudness.Loudness(-14.9, -2.7)), [])
