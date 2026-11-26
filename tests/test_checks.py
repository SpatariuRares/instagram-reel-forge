"""Project-declared checks (`[checks]` in reelforge.toml) run by `reelforge check`: after the
engine rules hold, every declared command runs in order from the project root without a shell,
with the post identifier appended."""

import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "tests" / "fixture" / "brand"
EXPLAINER = ROOT / "src" / "reelforge" / "examples" / "spiegazione"
POST = "prova"

CONFIG = """\
[folders]
content = "posts"
renders = "built"
examples = "trials"
brand = "pack"

[states]
drafts = "to-review"
approved = "ready"
published = "out"

[page]
type = "educational"
language = "it"
formats = ["reel", "carousel"]
"""


class ChecksCliTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.inside = self.root / "sub" / "dir"
        self.inside.mkdir(parents=True)
        pack = self.root / "pack"
        pack.mkdir()
        toml = (BRAND / "brand.toml").read_text().replace('"tests/', f'"{ROOT}/tests/')
        (pack / "brand.toml").write_text(toml)
        shutil.copy(BRAND / "voce.md", pack)
        self.write_config()

    def write_config(self, commands: list[list[str]] | None = None) -> None:
        extra = f"\n[checks]\ncommands = {json.dumps(commands)}\n" if commands is not None else ""
        (self.root / "reelforge.toml").write_text(CONFIG + extra)

    def add_post(self, folder: Path, caption: str | None = None) -> None:
        shutil.copytree(EXPLAINER, folder)
        if caption is not None:
            copy = folder / "copy.json"
            text = json.loads(copy.read_text())
            copy.write_text(json.dumps(text | {"caption": caption}, ensure_ascii=False))

    def write_script(self, name: str, code: str) -> Path:
        script = self.root / name
        script.write_text(textwrap.dedent(code))
        return script

    def run_check(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-P", "-m", "reelforge", "check", *args],
            cwd=self.inside,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def test_without_checks_a_valid_post_still_passes(self) -> None:
        self.add_post(self.root / "posts" / "to-review" / POST)
        done = self.run_check(POST)
        self.assertEqual(
            (done.returncode, done.stdout, done.stderr), (0, f"{POST}: the rules hold\n", "")
        )

    def test_passing_checks_run_in_order_from_project_root_with_post_id(self) -> None:
        self.add_post(self.root / "posts" / "to-review" / POST)
        log = self.root / "runs.jsonl"
        for name in ("first.py", "second.py"):
            self.write_script(
                name,
                f"""\
                import json, os, sys
                with open({str(log)!r}, "a") as handle:
                    handle.write(json.dumps([{name!r}, os.getcwd(), sys.argv[1:]]) + "\\n")
                """,
            )
        self.write_config([[sys.executable, "first.py", "--strict"], [sys.executable, "second.py"]])
        done = self.run_check(POST)
        self.assertEqual(
            (done.returncode, done.stdout, done.stderr), (0, f"{POST}: the rules hold\n", "")
        )
        recorded = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(
            recorded,
            [
                ["first.py", str(self.root), ["--strict", POST]],
                ["second.py", str(self.root), [POST]],
            ],
        )

    def test_example_post_runs_project_checks_too(self) -> None:
        self.add_post(self.root / "trials" / "trial-post")
        log = self.root / "example.log"
        self.write_script(
            "check_ex.py",
            f"""\
            import os, sys
            from pathlib import Path
            Path({str(log)!r}).write_text(f"{{os.getcwd()}}|{{sys.argv[1]}}")
            """,
        )
        self.write_config([[sys.executable, "check_ex.py"]])
        done = self.run_check("trial-post", "--example")
        self.assertEqual(
            (done.returncode, done.stdout, done.stderr), (0, "trial-post: the rules hold\n", "")
        )
        self.assertEqual(log.read_text(), f"{self.root}|trial-post")

    def test_engine_rule_failure_skips_project_checks(self) -> None:
        self.add_post(self.root / "posts" / "to-review" / POST, "Troppo lunga. " * 200)
        marker = self.root / "ran.txt"
        self.write_script(
            "never.py",
            f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\n",
        )
        self.write_config([[sys.executable, "never.py"]])
        done = self.run_check(POST)
        self.assertEqual(done.returncode, 1)
        self.assertIn("more than 2200", done.stderr)
        self.assertFalse(marker.exists())

    def test_failing_checks_exit_1_with_output_and_all_checks_run(self) -> None:
        self.add_post(self.root / "posts" / "to-review" / POST)
        order = self.root / "order.txt"
        self.write_script(
            "fail_loud.py",
            f"""\
            import sys
            from pathlib import Path
            with open({str(order)!r}, "a") as handle:
                handle.write("fail_loud\\n")
            print("stdout problem line")
            print("stderr problem line", file=sys.stderr)
            sys.exit(2)
            """,
        )
        self.write_script(
            "pass_mid.py",
            f"""\
            from pathlib import Path
            with open({str(order)!r}, "a") as handle:
                handle.write("pass_mid\\n")
            """,
        )
        self.write_script(
            "fail_quiet.py",
            f"""\
            import sys
            from pathlib import Path
            with open({str(order)!r}, "a") as handle:
                handle.write("fail_quiet\\n")
            sys.exit(4)
            """,
        )
        self.write_config(
            [
                [sys.executable, "fail_loud.py"],
                [sys.executable, "pass_mid.py"],
                [sys.executable, "fail_quiet.py"],
            ]
        )
        done = self.run_check(POST)
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, "")
        self.assertEqual(order.read_text().splitlines(), ["fail_loud", "pass_mid", "fail_quiet"])
        self.assertIn("fail_loud.py", done.stderr)
        self.assertIn("stderr problem line", done.stderr)
        self.assertIn("stdout problem line", done.stderr)
        self.assertIn("fail_quiet.py", done.stderr)
        self.assertIn("exit 4, without a message", done.stderr)


if __name__ == "__main__":
    unittest.main()
