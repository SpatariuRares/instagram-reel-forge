"""The `montage` commands (reelforge/cli.py): `montage assemble <id>` writes footage.mp4 and
voice.wav from cuts.json, `montage silences <id> [--json]` prints the speech ranges of each clip
of the footage folder and writes nothing. ffmpeg is answered by the fake of test_montage_media."""

import json
from unittest import mock

from reelforge import cli, media_probe, montage_media

from .examples import run_cli
from .test_docs import ROOT
from .test_handoff import HandoffProjectTest
from .test_montage_media import FakeRun


class MontageCliTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        self.fake = FakeRun()
        self.enterContext(mock.patch.object(media_probe, "run", self.fake))
        montage_media.has_tonemap.cache_clear()
        self.addCleanup(montage_media.has_tonemap.cache_clear)
        self.footage = self.root / "media" / "talk"
        self.footage.mkdir(parents=True)
        for name in ("take1.mov", "take2.mp4", "notes.txt"):
            (self.footage / name).write_bytes(b"clip")
        self.post = self.root / "content" / "drafts" / "talk"
        self.post.mkdir()
        copy = {"format": "montage", "footage": "media/talk", "caption": "A talk."}
        (self.post / "copy.json").write_text(json.dumps(copy))

    def write_cuts(self, cuts: list) -> None:
        (self.post / "cuts.json").write_text(json.dumps(cuts))

    def test_assemble_writes_the_footage_and_the_voice(self) -> None:
        self.write_cuts([{"clip": "take1.mov", "in": 0, "out": 2.5}])
        printed, code = run_cli("montage", "assemble", "talk")
        self.assertEqual(code, 0, printed)
        footage = self.root / "out" / "talk" / "montage" / "footage.mp4"
        voice = self.post / "voices" / "voice.wav"
        self.assertTrue(footage.is_file())
        self.assertTrue(voice.is_file())
        self.assertIn(str(footage), printed)
        self.assertIn(str(voice), printed)
        self.assertIn("2.50 s", printed)

    def test_assemble_stops_on_the_problems_of_the_cuts(self) -> None:
        self.write_cuts([{"clip": "take9.mov", "in": 0, "out": 1}])
        printed, code = run_cli("montage", "assemble", "talk")
        self.assertIsInstance(code, str)
        self.assertIn("talk: cut 1 (take9.mov)", code)
        self.assertEqual(self.fake.encodes(), [])

    def test_assemble_without_cuts_stops_with_one_line(self) -> None:
        printed, code = run_cli("montage", "assemble", "talk")
        self.assertIsInstance(code, str)
        self.assertIn("cuts.json is missing", code)

    def test_silences_prints_each_clip_and_writes_nothing(self) -> None:
        def written() -> list:
            return sorted([*(self.root / "content").rglob("*"), *(self.root / "out").rglob("*")])

        before = written()
        printed, code = run_cli("montage", "silences", "talk")
        self.assertEqual(code, 0, printed)
        self.assertIn("take1.mov", printed)
        self.assertIn("take2.mp4", printed)
        self.assertNotIn("notes.txt", printed)
        self.assertIn("0.00-2.10", printed)
        self.assertEqual(written(), before)

    def test_silences_as_json(self) -> None:
        printed, code = run_cli("montage", "silences", "talk", "--json")
        self.assertEqual(code, 0, printed)
        found = json.loads(printed)
        self.assertEqual(
            found,
            [
                {"clip": "take1.mov", "seconds": 10.0, "speech": [[0.0, 2.1], [2.93, 7.6]]},
                {"clip": "take2.mp4", "seconds": 10.0, "speech": [[0.0, 2.1], [2.93, 7.6]]},
            ],
        )

    def test_without_footage_it_stops(self) -> None:
        (self.post / "copy.json").write_text(json.dumps({"format": "montage"}))
        self.write_cuts([{"clip": "take1.mov", "in": 0, "out": 1}])
        for command in ("assemble", "silences"):
            with self.subTest(command=command):
                _, code = run_cli("montage", command, "talk")
                self.assertIsInstance(code, str)
                self.assertIn("`footage`", code)

    def test_a_wrong_montage_command_names_the_right_ones(self) -> None:
        _, code = run_cli("montage", "cut", "talk")
        self.assertIn("montage assemble <name>", code)

    def test_the_help_lists_the_montage_commands(self) -> None:
        printed, code = run_cli("--help")
        self.assertEqual(code, 0)
        self.assertIn("montage assemble <name>", printed)
        self.assertIn("montage silences <name> [--json]", printed)
        self.assertIn("montage", cli.COMMANDS)
        _, code = run_cli("montage", "--help")
        self.assertEqual(code, 0)

    def test_the_readme_lists_the_montage_commands(self) -> None:
        text = (ROOT / "README.md").read_text()
        self.assertIn("reelforge montage assemble <post>", text)
        self.assertIn("reelforge montage silences <post> [--json]", text)
