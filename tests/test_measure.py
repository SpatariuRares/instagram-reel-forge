"""The measuring script of the reel-critic skill (skills/reel-critic/scripts/measure.sh, #417): from
a project made with `reelforge init` and the example brand pack, a post name finds its reel and its
copy.json through `reelforge info --json`, and the script writes the contact sheet and the frames
with the Instagram zones. The reel is a short synthetic video made with ffmpeg, not a render."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "reel-critic" / "scripts" / "measure.sh"
EXAMPLES = ROOT / "examples"
POST = "compound-interest"


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class MeasureTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        scratch = Path(tmp.name).resolve()
        self.root = scratch / "page"
        self.root.mkdir()
        # A `reelforge` on PATH that runs this engine.
        self.bin = scratch / "bin"
        self.bin.mkdir()
        shim = self.bin / "reelforge"
        shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m reelforge "$@"\n')
        shim.chmod(0o755)
        self.env = os.environ | {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        done = self.run_in(
            self.root,
            "reelforge",
            "init",
            "--language",
            "en",
            "--brand-from",
            str(EXAMPLES / "brand"),
            "--post-type",
            "explainer",
        )
        self.assertEqual(done.returncode, 0, done.stderr)

    def run_in(self, cwd: Path, *argv: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            argv, cwd=cwd, env=self.env, capture_output=True, text=True, check=False, timeout=120
        )

    def add_reel(self, folder: Path) -> Path:
        """A 4 s moving test pattern as `folder`/reel.mp4."""
        folder.mkdir(parents=True)
        reel = folder / "reel.mp4"
        source = "testsrc=size=270x480:rate=10:duration=4"
        made = self.run_in(folder, "ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, str(reel))
        self.assertEqual(made.returncode, 0, made.stderr)
        return reel

    def test_a_post_name_finds_the_reel_and_the_texts_from_the_configuration(self) -> None:
        reel = self.add_reel(self.root / "out" / POST)
        drafts = self.root / "content" / "drafts" / POST
        drafts.mkdir(parents=True)
        shutil.copy(EXAMPLES / "posts" / POST / "copy.json", drafts)
        done = self.run_in(self.root, "bash", str(SCRIPT), POST, "1.5")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f"reel: {reel}", done.stdout)
        self.assertIn(f"copy: {drafts / 'copy.json'}", done.stdout)
        self.assertIn("video (width,height,fps): 270,480,10/1", done.stdout)
        self.assertIn("audio: no audio", done.stdout)
        self.assertIn("duration: 4.0s", done.stdout)
        critique = reel.parent / "critique"
        expected = ["contact-sheet.png"] + [
            f"frame-{t}s.png" for t in ("0", "0.5", "1", "2", "3", "1.5")
        ]
        self.assertEqual(sorted(p.name for p in critique.iterdir()), sorted(expected))

    def test_a_path_to_any_reel_and_an_output_folder(self) -> None:
        elsewhere = self.root.parent / "elsewhere"
        reel = self.add_reel(elsewhere / "trial")
        out = elsewhere / "direction"
        done = self.run_in(self.root, "bash", str(SCRIPT), str(reel), "--out", str(out))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("copy: not found", done.stdout)
        self.assertTrue((out / "contact-sheet.png").is_file())
        self.assertTrue((out / "frame-3s.png").is_file())

    def test_a_post_without_a_reel_stops_with_where_it_looked(self) -> None:
        done = self.run_in(self.root, "bash", str(SCRIPT), "missing")
        self.assertEqual(done.returncode, 1)
        self.assertIn(str(self.root / "out" / "missing" / "reel.mp4"), done.stderr)
        self.assertIn("reelforge render missing", done.stderr)

    def test_a_post_name_outside_a_project_stops_on_the_configuration(self) -> None:
        elsewhere = self.root.parent / "nowhere"
        elsewhere.mkdir()
        done = self.run_in(elsewhere, "bash", str(SCRIPT), POST)
        self.assertEqual(done.returncode, 1)
        self.assertIn("reelforge info failed", done.stderr)


if __name__ == "__main__":
    unittest.main()
