"""The ffprobe and ffmpeg adapter of the media probe (reelforge/media_probe.py), on a tiny video
made with ffmpeg: one second of a moving test pattern with a tone, and the same without audio."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import assets, hyperframes
from reelforge.media_probe import FFmpeg


def make(target: Path, audio: bool) -> None:
    sources = ["-f", "lavfi", "-i", "testsrc2=size=108x192:rate=10:duration=1"]
    if audio:
        sources += ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *sources, "-c:v", "libx264", "-pix_fmt", "yuv420p"]
        + (["-c:a", "aac"] if audio else [])
        + ["-shortest", target],
        check=True,
    )


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class FFmpegTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        cls.voiced, cls.mute = cls.folder / "tone.mp4", cls.folder / "mute.mp4"
        make(cls.voiced, audio=True)
        make(cls.mute, audio=False)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_it_reads_the_audio_stream_the_loudness_and_the_motion(self) -> None:
        probe = FFmpeg()
        self.assertTrue(probe.has_audio(self.voiced))
        self.assertFalse(probe.has_audio(self.mute))
        measured = probe.loudness(self.voiced)
        self.assertLess(measured.integrated, 0)
        self.assertLess(measured.peak, 0)
        pace = probe.motion(self.mute)
        self.assertAlmostEqual(pace.duration, 1.0, delta=0.1)
        self.assertEqual(pace.stills, [])

    def test_normalize_brings_the_reel_towards_the_social_level(self) -> None:
        reel = self.folder / "reel.mp4"
        shutil.copy(self.voiced, reel)
        after = FFmpeg().normalize(reel)
        self.assertLessEqual(after.peak, -1.0)
        self.assertTrue(FFmpeg().has_audio(reel))
        self.assertFalse((self.folder / "reel.loudness.mp4").exists())


class MissingBinaryTest(unittest.TestCase):
    def test_a_missing_ffprobe_or_ffmpeg_stops_with_one_message(self) -> None:
        with tempfile.TemporaryDirectory() as empty, mock.patch.dict(os.environ, {"PATH": empty}):
            for call, binary in ((FFmpeg().has_audio, "ffprobe"), (FFmpeg().loudness, "ffmpeg")):
                with self.subTest(binary=binary), self.assertRaises(SystemExit) as stop:
                    call(Path("reel.mp4"))
                self.assertEqual(
                    str(stop.exception.code),
                    f"{binary} not found: install FFmpeg (ffmpeg and ffprobe) and put it on PATH",
                )

    def test_the_music_track_and_the_stills_stop_with_the_same_message(self) -> None:
        # The length of a music track (assets.py) and the JPEG of a still (the HyperFrames
        # adapter) go through the media probe too: one place fails, with one message.
        with tempfile.TemporaryDirectory() as empty, mock.patch.dict(os.environ, {"PATH": empty}):
            (Path(empty) / "frame-1.png").write_bytes(b"png")
            stills = lambda _: hyperframes.capture_stills(Path(empty), Path(empty), "0")  # noqa: E731
            for call, binary in ((assets.track_seconds, "ffprobe"), (stills, "ffmpeg")):
                with (
                    self.subTest(binary=binary),
                    mock.patch.object(hyperframes, "hyperframes", lambda *a: None),
                    self.assertRaises(SystemExit) as stop,
                ):
                    call(Path("track.mp3"))
                self.assertEqual(
                    str(stop.exception.code),
                    f"{binary} not found: install FFmpeg (ffmpeg and ffprobe) and put it on PATH",
                )


if __name__ == "__main__":
    unittest.main()
