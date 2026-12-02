"""The Voiceover of a post in its reel: voice.wav and timings.json in the voices folder of the
post, as the `voice` skill writes them, set the scenes of the reel (one script block per scene)
and become a track of it, with the music lower underneath. A post without them keeps its reel as
it was. No network, no HyperFrames, no music: the voiceover is a silent WAV of the test."""

import dataclasses
import io
import json
import re
import shutil
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from reelforge import brand, render

# An explainer of the test project: the cover, two points and the closing block of the test brand
# pack (3 seconds): four scenes.
EXPLAINER = {
    "format": "explainer",
    "name": "Il faro",
    "hook": "Perché il faro gira? Tre risposte brevi. 💡",
    "emoji": "💡",
    "tag_hook": "Da sapere",
    "reel_seconds": 40,
    "caption": "Perché il faro gira? Tre risposte brevi. 💡\n\nUna prova del motore.",
    "slides": [
        {
            "tag": "Luce",
            "title": "Si vede da lontano",
            "text": "Un fascio stretto arriva.",
            "pose": "spiega",
        },
        {
            "tag": "Ritmo",
            "title": "Ogni faro ha il suo",
            "text": "Le pause dicono quale.",
            "pose": "indica",
        },
    ],
}
# The voiceover of the three voiced scenes: where each block starts, and the length of voice.wav.
STARTS = (0, 2.5, 6.25)
LENGTH = 9.8
RATE = 8000


def write_wav(target: Path, seconds: float) -> None:
    """A silent mono WAV of `seconds`."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(b"\0\0" * round(seconds * RATE))


def write_timings(target: Path, starts: tuple[float, ...]) -> None:
    """timings.json as voice.py writes it: one object per block, each ending a little before the
    next one starts (its pause)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    ends = [*(start - 0.4 for start in starts[1:]), LENGTH - 0.4]
    times = [
        {"n": n, "text": f"Frase {n}.", "start": start, "end": round(end, 3)}
        for n, (start, end) in enumerate(zip(starts, ends, strict=True), start=1)
    ]
    target.write_text(json.dumps(times, ensure_ascii=False, indent=1))


class VoiceoverTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.content, self.out = Path(tmp.name) / "content", Path(tmp.name) / "out"
        self.post = self.content / "faro"
        self.post.mkdir(parents=True)
        (self.post / "copy.json").write_text(json.dumps(EXPLAINER, ensure_ascii=False))
        self.voices = self.post / "voices"

    def voiced(self, starts: tuple[float, ...] = STARTS) -> None:
        write_wav(self.voices / "voice.wav", LENGTH)
        write_timings(self.voices / "timings.json", starts)

    def prepare(self) -> str:
        """`fill` of the post, with the music stubbed; the page of the reel."""
        self.music = []
        with (
            mock.patch.object(
                render, "music", lambda *a: (self.music.append(a[2]), "assets/music.mp3")[1]
            ),
            redirect_stdout(io.StringIO()),
        ):
            render.prepare("faro", self.content, self.out)
        return (self.out / "faro/reel/index.html").read_text()

    def test_each_script_block_sets_the_length_of_its_scene(self) -> None:
        self.voiced()
        source = self.prepare()
        # The cover until the second block, the first point until the third, the second point
        # until the end of voice.wav.
        self.assertRegex(source, r'id="cover"[^>]*data-start="0" data-duration="2.5"')
        self.assertIn('data-start="2.5" data-duration="3.75"', source)
        self.assertIn('data-start="6.25" data-duration="3.55"', source)

    def test_the_scenes_after_the_voiceover_keep_the_length_of_their_block(self) -> None:
        self.voiced()
        source = self.prepare()
        # The closing starts where the voiceover ends and lasts its 3 seconds: the reel 12.8, the
        # music 13.
        self.assertRegex(source, r'id="end"[^>]*data-start="9.8" data-duration="3"')
        self.assertRegex(source, r'id="root"[^>]*data-duration="12.8"')
        self.assertEqual(self.music, [13])

    def test_the_voiceover_is_a_track_of_its_own_and_the_music_plays_lower(self) -> None:
        self.voiced()
        source = self.prepare()
        audio = re.search(r'<audio [^>]*id="voiceover"[^>]*></audio>', source)
        self.assertIsNotNone(audio, "no <audio> of the voiceover")
        audio = audio[0]
        self.assertIn('src="assets/voice.wav"', audio)
        self.assertIn('data-start="0" data-duration="9.8"', audio)
        self.assertIn('data-volume="1"', audio)
        track = re.search(r'data-track-index="(\d+)"', audio)[1]
        self.assertEqual(source.count(f'data-track-index="{track}"'), 1)
        self.assertRegex(source, r'id="bgm"[^>]*data-volume="0.3"')

    def test_the_reel_project_has_its_copy_of_voice_wav(self) -> None:
        self.voiced()
        self.prepare()
        copy = self.out / "faro/reel/assets/voice.wav"
        self.assertEqual(copy.read_bytes(), (self.voices / "voice.wav").read_bytes())
        self.assertFalse((self.out / "faro/carousel/assets/voice.wav").exists())

    def test_one_file_of_the_voiceover_without_the_other_stops_naming_the_missing_one(self) -> None:
        for present, missing in (("voice.wav", "timings.json"), ("timings.json", "voice.wav")):
            with self.subTest(present=present):
                self.voiced()
                (self.voices / missing).unlink()
                with self.assertRaises(SystemExit) as stop:
                    self.prepare()
                message = str(stop.exception.code)
                self.assertIn(missing, message)
                self.assertIn("voiceover", message)
                self.assertNotIn("\n", message)

    def test_more_script_blocks_than_scenes_stops_before_writing_with_both_counts(self) -> None:
        self.voiced(starts=(0, 1.5, 3, 4.5, 6))
        with self.assertRaises(SystemExit) as stop:
            self.prepare()
        message = str(stop.exception.code)
        self.assertTrue(message.startswith("faro: "), message)
        self.assertIn("voiceover", message)
        self.assertRegex(message, r"\b5 blocks\b")
        self.assertRegex(message, r"\b4 scenes\b")
        self.assertNotIn("\n", message)
        # Neither the carousel nor the copy of voice.wav: fill stops before it writes.
        self.assertFalse(self.out.exists())

    def test_a_malformed_voiceover_stops_with_one_line_naming_the_file(self) -> None:
        # The file, what goes in it, a word of the problem the line must give.
        cases = {
            "wav not a WAV": ("voice.wav", b"not a wav", "not a WAV"),
            "timings not JSON": ("timings.json", b"[{", "not JSON"),
            "timings not a list": ("timings.json", b'{"start": 0}', "list"),
            "a block without start": ("timings.json", b'[{"start": 0}, {"n": 2}]', "block 2"),
            "a start not a number": ("timings.json", b'[{"start": "zero"}]', "block 1"),
            "a zero-length scene": (
                "timings.json",
                b'[{"start": 0}, {"start": 2.5}, {"start": 2.5}]',
                "block 3",
            ),
            "a start at the end": ("timings.json", b'[{"start": 0}, {"start": 9.8}]', "block 2"),
            "no block": ("timings.json", b"[]", "no block"),
        }
        for case, (name, data, problem) in cases.items():
            with self.subTest(case):
                self.voiced()
                (self.voices / name).write_bytes(data)
                with self.assertRaises(SystemExit) as stop:
                    self.prepare()
                message = str(stop.exception.code)
                self.assertIn(str(self.voices / name), message)
                self.assertIn(problem, message)
                self.assertNotIn("\n", message)
                self.assertFalse(self.out.exists())

    def test_without_a_voiceover_the_reel_is_the_one_of_before(self) -> None:
        # A reel prepared with a voiceover, then without: the same files as one that never had it.
        self.voiced()
        self.prepare()
        shutil.rmtree(self.voices)
        source = self.prepare()
        voiced, self.out = self.out, self.out.with_name("never")
        self.assertEqual(source, self.prepare())
        self.assertEqual(files(voiced / "faro/reel"), files(self.out / "faro/reel"))
        self.assertNotIn('id="voiceover"', source)
        self.assertRegex(source, r'id="bgm"[^>]*data-volume="0.8"')

    def test_the_speech_voice_settings_of_the_brand_pack_may_rename_the_files(self) -> None:
        settings = self.post.parent / "speech-voice.toml"
        settings.write_text('[files]\nvoice = "voce"\ntimings = "tempi.json"\n')
        pack = dataclasses.replace(brand.current(), knowledge={"speech_voice": settings})
        write_wav(self.voices / "voce.wav", LENGTH)
        write_timings(self.voices / "tempi.json", STARTS)
        with mock.patch.object(brand, "current", lambda: pack):
            source = self.prepare()
        self.assertIn('data-start="6.25" data-duration="3.55"', source)
        self.assertTrue((self.out / "faro/reel/assets/voice.wav").is_file())


def files(project: Path) -> list[str]:
    return sorted(str(path.relative_to(project)) for path in project.rglob("*"))


if __name__ == "__main__":
    unittest.main()
