"""The Presenter track file, owned by one module (presenter_track.py): written from the viseme
frames, the pose changes and the blinks, read back with its version check. The format and its
version are those of before, so the files already next to voice.wav keep working."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from reelforge import presenter_track
from reelforge.presenter_track import Track

from .test_voiceover import LENGTH, STARTS, write_timings, write_wav

TRACK = Track(
    mouth_rate=15,
    lead=0.03,
    visemes=("rest", "closed", "open", "wide"),
    bob_rate=15,
    bob=(0.0, 0.0, 0.42, 0.61),
    blink_duration=0.11,
    blinks=(1.9, 5.32),
    poses=((3.5, "indica"), (6.1, "pensa")),
)
# The same track as the presenter track step wrote it before this module.
WRITTEN = (
    '{"version":1,"mouth":{"rate":15,"lead":0.03,"visemes":["rest","closed","open","wide"]},'
    '"bob":{"rate":15,"envelope":[0.0,0.0,0.42,0.61]},'
    '"poses":[[3.5,"indica"],[6.1,"pensa"]],'
    '"blink":{"duration":0.11,"times":[1.9,5.32]}}\n'
)


class FormatTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.voices = Path(tmp.name) / "voices"
        write_wav(self.voices / "voice.wav", LENGTH)
        write_timings(self.voices / "timings.json", STARTS)
        self.file = self.voices / presenter_track.FILE

    def written(self, text: str) -> None:
        """A track file, newer than voice.wav and timings.json."""
        self.file.write_text(text)
        newer = (self.voices / "voice.wav").stat().st_mtime + 10
        os.utime(self.file, (newer, newer))

    def test_writing_then_reading_gives_the_same_track(self) -> None:
        presenter_track.write(self.voices, TRACK)
        self.assertEqual(presenter_track.read("faro", self.voices), TRACK)

    def test_the_file_is_written_as_before(self) -> None:
        self.assertEqual(presenter_track.write(self.voices, TRACK).read_text(), WRITTEN)

    def test_a_track_of_before_reads_unchanged(self) -> None:
        self.written(WRITTEN)
        self.assertEqual(presenter_track.read("faro", self.voices), TRACK)

    def test_a_track_without_poses_and_blinks_reads_without_them(self) -> None:
        self.written(
            '{"version": 1, "mouth": {"rate": 15, "lead": 0.03, "visemes": ["rest", "open"]},'
            ' "bob": {"rate": 15, "envelope": [0, 0.5]}}'
        )
        self.assertEqual(
            presenter_track.read("faro", self.voices),
            Track(15.0, 0.03, ("rest", "open"), 15.0, (0.0, 0.5)),
        )

    def test_no_file_no_track(self) -> None:
        self.assertIsNone(presenter_track.read("faro", self.voices))

    def test_an_unknown_version_is_refused_with_the_message_of_before(self) -> None:
        self.written(json.dumps({"version": 9}))
        with self.assertRaises(SystemExit) as stop:
            presenter_track.read("faro", self.voices)
        self.assertEqual(
            stop.exception.code,
            f"faro: {self.file} is not a presenter track (version 9, not 1):"
            " run `reelforge presenter-track faro`",
        )


if __name__ == "__main__":
    unittest.main()
