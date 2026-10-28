"""Le soglie del movimento di un reel (README, «Spiegazioni» e skill auxio-critica)."""

import unittest

from auxio_social import motion

STILL, SMALL, BEAT = 0.0, 0.002, 0.05  # quote di pixel cambiati in un fotogramma


def seconds(share: float, length: float) -> list[float]:
    return [share] * round(length * motion.FPS)


class MotionTest(unittest.TestCase):
    def test_a_slow_reel_lists_every_threshold_it_misses(self) -> None:
        # Come il primo reel: la copertina ferma, poi una scheda che si muove appena per 5 s.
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
                "fermo da 0.5 s per 2.5 s nei primi 3 s",
                "fermo da 9.0 s per 1.8 s, al più 1.5",
                "chiusura ferma per 2.2 s, al più 2",
                "fermo per il 48% del reel, al più il 25%",
                "5.0 s senza un colpo, al più 3",
            ],
        )

    def test_a_lively_reel_passes(self) -> None:
        # Un colpo ogni 2 s, in mezzo righe che si accendono; la chiusura ferma 1 s.
        changed = (seconds(BEAT, 0.4) + seconds(SMALL, 1.6)) * 6 + seconds(STILL, 1)
        measured = motion.measure(changed, len(changed) / motion.FPS)
        self.assertEqual(motion.problems(measured), [])
        self.assertEqual(measured.stills, [(12.0, 13.0)])
        # L'ultima riga che si accende e la chiusura ferma: 1,6 + 1 s senza colpi.
        self.assertEqual(measured.quiet, 2.6)


if __name__ == "__main__":
    unittest.main()
