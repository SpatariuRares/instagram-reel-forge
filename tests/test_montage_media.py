"""The footage of a montage reel (reelforge/montage_media.py): the cuts of cuts.json, their
problems, the assembly of footage.mp4 and voice.wav and the speech ranges of a clip. The unit
tests answer ffprobe and ffmpeg with a fake `media_probe.run`; one test runs the real ffmpeg on
two tiny synthetic clips."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import loudness, media_probe, montage_media
from reelforge.loudness import Loudness
from reelforge.media_probe import FFmpeg, MemoryProbe
from reelforge.montage_media import Cut, MontageError

# A silencedetect log: silence from 2.0 to 3.0 s and from 7.5 s to the end of a 10 s clip.
SILENCE_LOG = """\
[silencedetect @ 0x1] silence_start: 2
[silencedetect @ 0x1] silence_end: 3 | silence_duration: 1
[silencedetect @ 0x1] silence_start: 7.5
"""


class FakeRun:
    """`media_probe.run` for tests: the duration, colour transfer and audio of each clip are set
    in advance; an ffmpeg encode writes its outputs (every path argument not there yet) so the
    files exist after it, and every call is kept."""

    def __init__(self, seconds: float = 10.0, transfer: str = "bt709", audio: bool = True):
        self.seconds, self.transfer, self.audio = seconds, transfer, audio
        self.calls: list[list[str]] = []

    def __call__(self, args: list, text: bool = True) -> subprocess.CompletedProcess:
        args = [str(arg) for arg in args]
        self.calls.append(args)
        out, err = "", ""
        joined = " ".join(args)
        if args[0] == "ffprobe" and "format=duration" in joined:
            out = f"{self.seconds}\n"
        elif args[0] == "ffprobe" and "stream=color_transfer" in joined:
            out = f"{self.transfer}\n"
        elif args[0] == "ffprobe" and "-select_streams" in args and "a" in args:
            out = "1\n" if self.audio else ""
        elif args[0] == "ffmpeg" and "-filters" in args:
            out = " .. tonemap V->V\n"
        elif args[0] == "ffmpeg" and "silencedetect" in joined:
            err = SILENCE_LOG
        elif args[0] == "ffmpeg":
            for arg in args[1:]:
                path = Path(arg)
                if path.suffix in (".mp4", ".wav", ".mkv", ".txt") and not path.exists():
                    if path.parent.is_dir():
                        path.write_bytes(b"media")
        return subprocess.CompletedProcess(args, 0, out, err)

    def encodes(self) -> list[list[str]]:
        return [c for c in self.calls if c[0] == "ffmpeg" and "-filters" not in c]


class Project(unittest.TestCase):
    """A project root with a footage folder of two clips and a post folder."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.footage = self.root / "media" / "reel"
        self.footage.mkdir(parents=True)
        for name in ("take1.mov", "take2.mov"):
            (self.footage / name).write_bytes(b"clip")
        self.post = self.root / "content" / "drafts" / "reel"
        self.post.mkdir(parents=True)
        self.renders = self.root / "out"
        self.copy = {"format": "montage", "footage": "media/reel"}
        self.fake = FakeRun()
        self.enterContext(mock.patch.object(media_probe, "run", self.fake))
        montage_media.has_tonemap.cache_clear()
        self.addCleanup(montage_media.has_tonemap.cache_clear)

    def write_cuts(self, cuts: object) -> None:
        (self.post / "cuts.json").write_text(json.dumps(cuts))


class LoadCutsTest(Project):
    def test_the_cuts_in_order_with_their_defaults(self) -> None:
        self.write_cuts(
            [
                {"clip": "take1.mov", "in": 0.5, "out": 2},
                {"clip": "take2.mov", "in": 1, "out": 3.25, "zoom": 1.2, "focus": [0.4, 0.3]},
            ]
        )
        self.assertEqual(
            montage_media.load_cuts(self.post),
            [
                Cut("take1.mov", 0.5, 2.0, 1.0, (0.5, 0.5)),
                Cut("take2.mov", 1.0, 3.25, 1.2, (0.4, 0.3)),
            ],
        )

    def test_a_missing_cuts_json_stops_naming_it(self) -> None:
        with self.assertRaisesRegex(MontageError, r"cuts\.json is missing"):
            montage_media.load_cuts(self.post)

    def test_a_malformed_cuts_json_stops_naming_the_cut(self) -> None:
        for cuts, message in (
            ("not json", r"cuts\.json: not JSON"),
            ({"clip": "take1.mov"}, r"cuts\.json: a list of cuts"),
            ([{"clip": "take1.mov", "in": 0}], r"cut 1: .*`out`"),
            ([{"clip": "take1.mov", "in": 0, "out": 1}, {"in": 0, "out": 1}], r"cut 2: .*`clip`"),
            ([{"clip": "take1.mov", "in": 0, "out": 1, "zoom": "big"}], r"cut 1: .*`zoom`"),
            ([{"clip": "take1.mov", "in": 0, "out": 1, "focus": [0.5]}], r"cut 1: .*`focus`"),
        ):
            with self.subTest(cuts=cuts):
                if isinstance(cuts, str):
                    (self.post / "cuts.json").write_text(cuts)
                else:
                    self.write_cuts(cuts)
                with self.assertRaisesRegex(MontageError, message):
                    montage_media.load_cuts(self.post)


class CutProblemsTest(Project):
    def test_good_cuts_have_no_problems(self) -> None:
        cuts = [Cut("take1.mov", 0, 2, 1.0, (0.5, 0.5)), Cut("take2.mov", 1, 10, 1.3, (0, 1))]
        self.assertEqual(montage_media.cut_problems(self.root, self.copy, cuts), [])

    def test_each_problem_names_the_cut_and_its_clip(self) -> None:
        cuts = [
            Cut("take3.mov", 0, 1, 1.0, (0.5, 0.5)),
            Cut("take1.mov", 2, 2, 1.0, (0.5, 0.5)),
            Cut("take1.mov", 9, 10.5, 1.0, (0.5, 0.5)),
            Cut("take2.mov", 0, 1, 0.8, (0.5, 0.5)),
            Cut("take2.mov", 0, 1, 1.0, (1.2, -0.1)),
        ]
        problems = montage_media.cut_problems(self.root, self.copy, cuts)
        self.assertEqual(len(problems), 5, problems)
        for n, (clip, words) in enumerate(
            (
                ("take3.mov", "is not in"),
                ("take1.mov", "not before"),
                ("take1.mov", "past the end"),
                ("take2.mov", "zoom"),
                ("take2.mov", "focus"),
            ),
            start=1,
        ):
            with self.subTest(cut=n):
                self.assertIn(f"cut {n} ({clip})", problems[n - 1])
                self.assertIn(words, problems[n - 1])

    def test_without_the_footage_folder_one_problem(self) -> None:
        cut = [Cut("take1.mov", 0, 1, 1.0, (0.5, 0.5))]
        self.assertRegex(
            montage_media.cut_problems(self.root, {"format": "montage"}, cut)[0], r"`footage`"
        )
        problems = montage_media.cut_problems(self.root, {"footage": "media/none"}, cut)
        self.assertEqual(len(problems), 1)
        self.assertIn("media/none", problems[0])


class AssembleTest(Project):
    def setUp(self) -> None:
        super().setUp()
        self.write_cuts(
            [
                {"clip": "take1.mov", "in": 0, "out": 2},
                {"clip": "take2.mov", "in": 1, "out": 2.5, "zoom": 1.25, "focus": [0.3, 0.4]},
            ]
        )

    def assemble(self) -> montage_media.Assembly:
        return montage_media.assemble(self.root, self.post, self.renders, self.copy)

    def test_it_writes_the_footage_and_the_voice(self) -> None:
        done = self.assemble()
        self.assertEqual(done.footage, self.renders / "reel" / "montage" / "footage.mp4")
        self.assertEqual(done.voice, self.post / "voices" / "voice.wav")
        self.assertTrue(done.footage.is_file())
        self.assertTrue(done.voice.is_file())
        self.assertAlmostEqual(done.seconds, 3.5)
        encodes = " ".join(" ".join(c) for c in self.fake.encodes())
        for expected in (
            "scale=1080:1920",
            "fps=30",
            "libx264",
            "yuv420p",
            "afade=t=in:d=0.012",
            "highpass=f=80",
            "afftdn",
            "acompressor",
            "aac",
            "pcm_s16le",
            "/1.25",
            "0.3*iw",
            "0.4*ih",
        ):
            self.assertIn(expected, encodes)
        self.assertNotIn("tonemap", encodes)
        self.assertFalse((self.renders / "reel" / "montage" / "work").exists())

    def test_an_unchanged_edit_is_not_encoded_again(self) -> None:
        first = self.assemble()
        before = len(self.fake.encodes())
        again = self.assemble()
        self.assertEqual(len(self.fake.encodes()), before)
        self.assertEqual(again, first)

    def test_a_changed_cut_or_clip_is_encoded_again(self) -> None:
        self.assemble()
        for change in (
            lambda: self.write_cuts([{"clip": "take1.mov", "in": 0, "out": 1}]),
            lambda: os.utime(self.footage / "take1.mov", (1, 1)),
            lambda: (self.footage / "take1.mov").write_bytes(b"longer clip"),
        ):
            before = len(self.fake.encodes())
            change()
            self.assemble()
            self.assertGreater(len(self.fake.encodes()), before)

    def test_a_new_engine_version_encodes_again(self) -> None:
        self.assemble()
        before = len(self.fake.encodes())
        with mock.patch.object(montage_media, "engine_version", lambda: "99.0.0"):
            self.assemble()
        self.assertGreater(len(self.fake.encodes()), before)

    def test_an_hdr_clip_is_tone_mapped_to_sdr(self) -> None:
        for transfer in ("arib-std-b67", "smpte2084"):
            with self.subTest(transfer=transfer):
                self.fake.transfer = transfer
                self.write_cuts([{"clip": "take1.mov", "in": 0, "out": 1, "zoom": 1}])
                self.assemble()
                last = " ".join(self.fake.encodes()[-2])
                self.assertIn("bt709", last)
                self.assertTrue("tonemap" in last or "colorspace" in last, last)

    def test_a_clip_without_audio_gets_silence(self) -> None:
        self.fake.audio = False
        self.assemble()
        self.assertIn("anullsrc", " ".join(self.fake.encodes()[0]))

    def test_bad_cuts_stop_before_encoding(self) -> None:
        self.write_cuts([{"clip": "take9.mov", "in": 0, "out": 1}])
        with self.assertRaisesRegex(MontageError, r"cut 1 \(take9\.mov\)"):
            self.assemble()
        self.assertEqual(self.fake.encodes(), [])


class SilencesTest(Project):
    def test_the_speech_ranges_with_their_pads(self) -> None:
        ranges = montage_media.silences(self.footage / "take1.mov")
        self.assertEqual(ranges, [(0.0, 2.1), (2.93, 7.6)])
        command = next(" ".join(c) for c in self.fake.calls if "silencedetect" in " ".join(c))
        self.assertIn("silencedetect=n=-38dB:d=0.32", command)

    def test_short_gaps_are_merged(self) -> None:
        ranges = montage_media.silences(self.footage / "take1.mov", pad_in=0.5, pad_out=0.45)
        self.assertEqual(ranges, [(0.0, 7.95)])


class NormalizeTargetTest(unittest.TestCase):
    def test_the_target_reaches_the_gain(self) -> None:
        seen = []
        measured = Loudness(-20.0, -6.0)
        probe = FFmpeg()
        with (
            mock.patch.object(FFmpeg, "loudness", lambda self, media: measured),
            mock.patch.object(loudness, "gain", lambda m, t=loudness.TARGET: seen.append(t) or 0),
        ):
            probe.normalize(Path("reel.mp4"))
            probe.normalize(Path("reel.mp4"), target=-14.0)
        self.assertEqual(seen, [loudness.TARGET, -14.0])

    def test_the_memory_probe_keeps_the_target(self) -> None:
        probe = MemoryProbe()
        probe.normalize(Path("reel.mp4"))
        probe.normalize(Path("reel.mp4"), target=-14.0)
        self.assertEqual(probe.targets, [loudness.TARGET, -14.0])


def clip(target: Path, seconds: float, gap: tuple[float, float]) -> None:
    """A 320x240 test pattern at 30 fps with a 440 Hz tone, silent between `gap`."""
    a, b = gap
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=30:duration={seconds}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-af", f"volume=enable='between(t,{a},{b})':volume=0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(target),
        ],
        check=True,
    )  # fmt: skip


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class RealFFmpegTest(unittest.TestCase):
    def test_two_cuts_with_a_punch_in(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            footage = root / "media"
            footage.mkdir()
            clip(footage / "a.mp4", 3, (1.0, 2.0))
            clip(footage / "b.mp4", 2, (5.0, 6.0))
            post = root / "post"
            post.mkdir()
            cuts = [
                {"clip": "a.mp4", "in": 0.2, "out": 2.7},
                {"clip": "b.mp4", "in": 0.5, "out": 1.5, "zoom": 1.5, "focus": [0.3, 0.6]},
            ]
            (post / "cuts.json").write_text(json.dumps(cuts))
            done = montage_media.assemble(root, post, root / "out", {"footage": "media"})
            self.assertAlmostEqual(done.seconds, 3.5, delta=0.04)
            self.assertEqual(media_probe.video_size(done.footage), (1080, 1920))
            rate = media_probe.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                 "stream=r_frame_rate,codec_name,pix_fmt", "-of", "csv=p=0", str(done.footage)]
            ).stdout.strip()  # fmt: skip
            self.assertEqual(rate.split(","), ["h264", "yuv420p", "30/1"])
            self.assertAlmostEqual(media_probe.duration(done.footage), 3.5, delta=0.1)
            self.assertAlmostEqual(media_probe.duration(done.voice), 3.5, delta=0.05)
            speech = montage_media.silences(footage / "a.mp4")
            self.assertEqual(len(speech), 2, speech)
            self.assertAlmostEqual(speech[0][1], 1.1, delta=0.1)
            self.assertAlmostEqual(speech[1][0], 1.93, delta=0.1)


if __name__ == "__main__":
    unittest.main()
