"""The frontier script of the `to-briefs` skill (skills/to-briefs/scripts/frontier.py, #86): given
a folder of post work folders (the renders folder, or the examples folder for a test post), it reads
each `<id>/brief.md`, whose TOML header sits between `+++` lines, and lists every Post brief as
ready (all blockers done, itself not done), blocked (with the ids still blocking it), in progress
or done. It reports each problem of the headers in one line naming the brief and the field, and
exits non-zero on any problem. `--json` gives the same for skills.

The tests build temporary folders of briefs and read only the script's output and exit code."""

import contextlib
import importlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "to-briefs" / "scripts" / "frontier.py"
sys.path.insert(0, str(SCRIPT.parent))
frontier = importlib.import_module("frontier")


def header(**fields: object) -> str:
    """A TOML header from Python values (strings, lists of strings)."""
    lines = []
    for key, value in fields.items():
        if isinstance(value, list):
            lines.append(f"{key} = [{', '.join(json.dumps(v) for v in value)}]")
        else:
            lines.append(f"{key} = {json.dumps(value)}")
    return "\n".join(lines)


class FrontierTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.renders = Path(tmp.name)

    def brief(self, name: str, raw: str | None = None, **fields: object) -> None:
        """Write `<renders>/<name>/brief.md`: a post brief with id `name` and sane defaults, or
        `raw` text. A field given as None is left out of the header."""
        folder = self.renders / name
        folder.mkdir(parents=True, exist_ok=True)
        if raw is None:
            values: dict[str, object] = {
                "id": name,
                "kind": "post",
                "type": "explainer",
                "formats": ["reel"],
                "blocked_by": [],
                "status": "ready",
                "plan": "plans/2026-12-01.md",
            }
            values.update(fields)
            values = {key: value for key, value in values.items() if value is not None}
            raw = f"+++\n{header(**values)}\n+++\n\n## Angle\n\nAn angle.\n"
        (folder / "brief.md").write_text(raw)

    def run_script(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = frontier.main([str(self.renders), *args])
        return code, out.getvalue()

    def json_out(self) -> tuple[int, dict]:
        code, out = self.run_script("--json")
        return code, json.loads(out)

    def test_a_brief_without_blockers_is_ready(self) -> None:
        self.brief("compound-interest")
        code, out = self.run_script()
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["ready        compound-interest"])

    def test_a_resource_blocks_two_posts_until_it_is_done(self) -> None:
        self.brief("winter-outfit", kind="resource", type=None, formats=None)
        self.brief("rent-or-buy", blocked_by=["winter-outfit"])
        self.brief("emergency-fund", blocked_by=["winter-outfit"])
        code, out = self.run_script()
        self.assertEqual(code, 0)
        self.assertEqual(
            out.splitlines(),
            [
                "blocked      emergency-fund  by winter-outfit",
                "blocked      rent-or-buy  by winter-outfit",
                "ready        winter-outfit  (resource)",
            ],
        )

        self.brief("winter-outfit", kind="resource", type=None, formats=None, status="done")
        code, out = self.run_script()
        self.assertEqual(code, 0)
        self.assertEqual(
            out.splitlines(),
            [
                "ready        emergency-fund",
                "ready        rent-or-buy",
                "done         winter-outfit  (resource)",
            ],
        )

    def test_json_gives_each_brief_with_its_state_and_blockers(self) -> None:
        self.brief("winter-outfit", kind="resource", type=None, formats=None)
        self.brief("rent-or-buy", blocked_by=["winter-outfit"], status="ready")
        self.brief("old-post", status="done")
        self.brief("emergency-fund", status="in-progress")
        code, data = self.json_out()
        self.assertEqual(code, 0)
        folder = self.renders
        self.assertEqual(
            data,
            {
                "briefs": [
                    {
                        "id": "emergency-fund",
                        "kind": "post",
                        "status": "in-progress",
                        "state": "in-progress",
                        "waiting_on": [],
                        "path": str(folder / "emergency-fund" / "brief.md"),
                    },
                    {
                        "id": "old-post",
                        "kind": "post",
                        "status": "done",
                        "state": "done",
                        "waiting_on": [],
                        "path": str(folder / "old-post" / "brief.md"),
                    },
                    {
                        "id": "rent-or-buy",
                        "kind": "post",
                        "status": "ready",
                        "state": "blocked",
                        "waiting_on": ["winter-outfit"],
                        "path": str(folder / "rent-or-buy" / "brief.md"),
                    },
                    {
                        "id": "winter-outfit",
                        "kind": "resource",
                        "status": "ready",
                        "state": "ready",
                        "waiting_on": [],
                        "path": str(folder / "winter-outfit" / "brief.md"),
                    },
                ],
                "problems": [],
            },
        )

    def test_an_empty_folder_has_no_briefs(self) -> None:
        self.assertEqual(self.json_out(), (0, {"briefs": [], "problems": []}))
        self.assertEqual(self.run_script(), (0, f"no briefs in {self.renders}\n"))

    def assert_problem(self, line: str, brief: str, field: str) -> None:
        """One problem: its line in the text output, its entry in --json, exit code 1."""
        code, out = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn(line, out.splitlines())
        code, data = self.json_out()
        self.assertEqual(code, 1)
        message = line.removeprefix(f"{brief}: {field}: ")
        self.assertEqual(data["problems"], [{"brief": brief, "field": field, "message": message}])

    def test_a_missing_required_field_is_a_problem(self) -> None:
        self.brief("rent-or-buy", formats=None)
        self.assert_problem(
            "rent-or-buy: formats: missing required field", "rent-or-buy", "formats"
        )

    def test_a_resource_needs_no_type_or_formats_but_needs_a_status(self) -> None:
        self.brief("winter-outfit", kind="resource", type=None, formats=None, status=None)
        self.assert_problem(
            "winter-outfit: status: missing required field", "winter-outfit", "status"
        )

    def test_an_unknown_kind_is_a_problem(self) -> None:
        self.brief("rent-or-buy", kind="video")
        self.assert_problem(
            'rent-or-buy: kind: unknown kind "video" (post or resource)', "rent-or-buy", "kind"
        )

    def test_an_unknown_status_is_a_problem(self) -> None:
        self.brief("rent-or-buy", status="todo")
        self.assert_problem(
            'rent-or-buy: status: unknown status "todo" (ready, in-progress or done)',
            "rent-or-buy",
            "status",
        )

    def test_blocked_by_naming_no_brief_is_a_problem(self) -> None:
        self.brief("rent-or-buy", blocked_by=["ghost"])
        self.assert_problem(
            'rent-or-buy: blocked_by: names no brief "ghost"', "rent-or-buy", "blocked_by"
        )

    def test_a_cycle_is_a_problem(self) -> None:
        self.brief("a-post", blocked_by=["b-post"])
        self.brief("b-post", blocked_by=["a-post"])
        self.brief("c-post")
        self.assert_problem(
            "a-post: blocked_by: cycle a-post -> b-post -> a-post", "a-post", "blocked_by"
        )
        code, out = self.run_script()
        self.assertIn("ready        c-post", out.splitlines())

    def test_a_brief_without_a_header_is_a_problem(self) -> None:
        self.brief("rent-or-buy", raw="## Angle\n\nNo header.\n")
        self.assert_problem("rent-or-buy: header: no +++ header", "rent-or-buy", "header")

    def test_a_header_that_is_not_toml_is_a_problem(self) -> None:
        self.brief("rent-or-buy", raw='+++\nid = "rent-or-buy\n+++\n')
        code, data = self.json_out()
        self.assertEqual(code, 1)
        [problem] = data["problems"]
        self.assertEqual((problem["brief"], problem["field"]), ("rent-or-buy", "header"))
        self.assertTrue(problem["message"].startswith("invalid TOML"))

    def test_every_problem_gets_its_own_line(self) -> None:
        self.brief("rent-or-buy", kind="video", blocked_by=["ghost"])
        self.brief("emergency-fund", status="todo", type=None)
        code, data = self.json_out()
        self.assertEqual(code, 1)
        self.assertEqual(
            [(p["brief"], p["field"]) for p in data["problems"]],
            [
                ("emergency-fund", "type"),
                ("emergency-fund", "status"),
                ("rent-or-buy", "kind"),
                ("rent-or-buy", "blocked_by"),
            ],
        )

    def test_a_missing_folder_is_reported_in_one_line(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = frontier.main([str(self.renders / "nowhere")])
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), f"{self.renders / 'nowhere'}: no such folder or plan\n")

    def test_the_skill_runs_it_as_a_script(self) -> None:
        self.brief("rent-or-buy", blocked_by=["ghost"])
        done = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.renders), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.returncode, 1)
        self.assertEqual(json.loads(done.stdout)["briefs"][0]["waiting_on"], ["ghost"])

    def test_in_progress_and_done_briefs_are_not_ready(self) -> None:
        self.brief("a-post", status="in-progress")
        self.brief("b-post", status="done")
        self.brief("c-post", blocked_by=["a-post", "b-post"])
        code, out = self.run_script()
        self.assertEqual(code, 0)
        self.assertEqual(
            out.splitlines(),
            [
                "in progress  a-post",
                "done         b-post",
                "blocked      c-post  by a-post",
            ],
        )

    def plan(self, name: str = "2026-12-01.md") -> Path:
        """Write `<renders>/plans/<name>`, a Batch plan, and return its path."""
        path = self.renders / "plans" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("# Batch plan\n")
        return path

    def run_on(self, target: Path, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = frontier.main([str(target), *args])
        return code, out.getvalue()

    def test_a_batch_plan_lists_only_the_briefs_that_name_it(self) -> None:
        plan = self.plan("2026-12-01.md")
        self.plan("2026-11-01.md")
        self.brief("winter-outfit", kind="resource", type=None, formats=None)
        self.brief("rent-or-buy", blocked_by=["winter-outfit"])
        self.brief("old-post", plan="plans/2026-11-01.md", status="done")
        self.brief("loose-post", plan=None)
        code, out = self.run_on(plan)
        self.assertEqual(code, 0)
        self.assertEqual(
            out.splitlines(),
            [
                "blocked      rent-or-buy  by winter-outfit",
                "ready        winter-outfit  (resource)",
            ],
        )

    def test_a_batch_plan_gives_json_too(self) -> None:
        plan = self.plan()
        self.brief("rent-or-buy")
        self.brief("old-post", plan="plans/2026-11-01.md")
        code, out = self.run_on(plan, "--json")
        self.assertEqual(code, 0)
        self.assertEqual([b["id"] for b in json.loads(out)["briefs"]], ["rent-or-buy"])

    def test_a_brief_of_another_plan_still_blocks_and_frees(self) -> None:
        plan = self.plan()
        self.brief(
            "winter-outfit",
            kind="resource",
            type=None,
            formats=None,
            plan="plans/2026-11-01.md",
            status="done",
        )
        self.brief("rent-or-buy", blocked_by=["winter-outfit"])
        self.assertEqual(self.run_on(plan), (0, "ready        rent-or-buy\n"))

    def test_a_batch_plan_without_briefs_says_so(self) -> None:
        plan = self.plan()
        self.brief("old-post", plan="plans/2026-11-01.md")
        self.assertEqual(self.run_on(plan), (0, f"no briefs in {plan}\n"))

    def test_a_missing_plan_file_is_reported_in_one_line(self) -> None:
        missing = self.renders / "plans" / "nope.md"
        self.assertEqual(self.run_on(missing), (2, f"{missing}: no such folder or plan\n"))

    def test_a_brief_blocked_by_a_broken_brief_reports_only_the_broken_one(self) -> None:
        self.brief("winter-outfit", raw="## Angle\n\nNo header.\n")
        self.brief("rent-or-buy", blocked_by=["winter-outfit"])
        self.assert_problem("winter-outfit: header: no +++ header", "winter-outfit", "header")
        code, out = self.run_script()
        self.assertIn("blocked      rent-or-buy  by winter-outfit", out.splitlines())

    def test_an_id_that_differs_from_its_folder_is_a_problem(self) -> None:
        self.brief("rent-or-buy", id="rent-or-buy-2")
        self.assert_problem(
            'rent-or-buy: id: "rent-or-buy-2" differs from the folder name',
            "rent-or-buy",
            "id",
        )

    def test_two_briefs_with_the_same_id_are_a_problem(self) -> None:
        self.brief("a-copy", id="rent-or-buy")
        self.brief("rent-or-buy")
        code, out = self.run_script()
        self.assertEqual(code, 1)
        self.assertEqual(
            out.splitlines(),
            [
                'a-copy: id: "rent-or-buy" differs from the folder name',
                'a-copy: id: "rent-or-buy" is also the id of rent-or-buy',
                'rent-or-buy: id: "rent-or-buy" is also the id of a-copy',
            ],
        )


if __name__ == "__main__":
    unittest.main()
