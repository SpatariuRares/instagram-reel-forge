"""The status script of the Post briefs (skills/to-briefs/scripts/brief_status.py, #87): it sets
the `status` of one brief's TOML header to `ready`, `in-progress` or `done`, the step
`prepare-post` takes when it starts a post with a brief and when the owner approves it. Only the
status line of the header changes; the body (angle, hook, log) stays byte for byte.

The tests write a brief in a temporary folder, run the script and read only its output, its exit
code and the brief it rewrites (through the frontier script, the reader the skills use)."""

import contextlib
import importlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "to-briefs" / "scripts"
sys.path.insert(0, str(SCRIPTS))
brief_status = importlib.import_module("brief_status")
frontier = importlib.import_module("frontier")

BRIEF = """+++
id = "rent-or-buy"
kind = "post"
type = "explainer"
formats = ["reel", "carousel"]
blocked_by = []
status = "ready"
plan = ""
+++

## Hook

Renting is not throwing money away. status = "ready" stays in the body.

## Log
"""


class BriefStatusTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.renders = Path(tmp.name)
        self.path = self.renders / "rent-or-buy" / "brief.md"
        self.path.parent.mkdir()
        self.path.write_text(BRIEF, encoding="utf-8")

    def run_script(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = brief_status.main(list(args))
            except SystemExit as exit:
                code = exit.code
        return code, out.getvalue(), err.getvalue()

    def states(self) -> dict[str, str]:
        return {b["id"]: b["state"] for b in frontier.frontier(self.renders)["briefs"]}

    def test_sets_the_status_and_keeps_the_body(self) -> None:
        code, out, _ = self.run_script(str(self.path), "in-progress")

        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "rent-or-buy: ready -> in-progress")
        self.assertEqual(self.states(), {"rent-or-buy": "in-progress"})
        self.assertEqual(
            self.path.read_text(encoding="utf-8"),
            BRIEF.replace('status = "ready"\nplan', 'status = "in-progress"\nplan'),
        )

    def test_done_frees_the_briefs_it_blocks(self) -> None:
        post = self.renders / "emergency-fund" / "brief.md"
        post.parent.mkdir()
        post.write_text(
            BRIEF.replace("rent-or-buy", "emergency-fund").replace(
                "blocked_by = []", 'blocked_by = ["rent-or-buy"]'
            ),
            encoding="utf-8",
        )
        self.assertEqual(self.states()["emergency-fund"], "blocked")

        code, out, _ = self.run_script(str(self.path), "done")

        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "rent-or-buy: ready -> done")
        self.assertEqual(self.states(), {"emergency-fund": "ready", "rent-or-buy": "done"})

    def test_runs_as_a_script_from_any_folder(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "brief_status.py"), str(self.path), "done"],
            capture_output=True,
            text=True,
            cwd=self.renders,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "rent-or-buy: ready -> done")

    def test_unknown_status_is_refused_and_the_brief_unchanged(self) -> None:
        code, _, err = self.run_script(str(self.path), "approved")

        self.assertEqual(code, 2)
        self.assertIn("approved", err)
        self.assertEqual(self.path.read_text(encoding="utf-8"), BRIEF)

    def test_missing_brief(self) -> None:
        code, out, err = self.run_script(str(self.renders / "nope" / "brief.md"), "done")

        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("no such file", err)

    def test_brief_without_header_is_a_problem_and_unchanged(self) -> None:
        self.path.write_text('## Hook\n\nstatus = "ready"\n', encoding="utf-8")

        code, out, err = self.run_script(str(self.path), "done")

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("no +++ header", err)
        self.assertEqual(self.path.read_text(encoding="utf-8"), '## Hook\n\nstatus = "ready"\n')

    def test_header_without_status_is_a_problem_and_unchanged(self) -> None:
        text = BRIEF.replace('status = "ready"\n', "")
        self.path.write_text(text, encoding="utf-8")

        code, out, err = self.run_script(str(self.path), "done")

        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("no status line in the header", err)
        self.assertEqual(self.path.read_text(encoding="utf-8"), text)


if __name__ == "__main__":
    unittest.main()
