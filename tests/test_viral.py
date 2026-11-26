"""The script of the `viral` skill (#420): it ranks the collected reels by multiplier, names the
hook formulas in the content language and writes the report to the `swipe` knowledge file of the
project, read from `reelforge info --json`."""

import ast
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "viral" / "scripts" / "multiplier.py"
SKILL = ROOT / "skills" / "viral" / "SKILL.md"

spec = importlib.util.spec_from_file_location("multiplier", SCRIPT)
multiplier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(multiplier)

HEADER = "account\tmedian\tviews\thook\tmetric\ttype\tmotion\turl"
REELS = [
    "money.daily\t1000\t5000\tHow much do you really need to save?\tviews\texplainer\tyes\thttps://e/1",
    "money.daily\t1000\t900\tThe budget nobody tells you about\tviews\texplainer\tno\t",
    "cash.club\t200\t800\tShe used to work two jobs\tlikes\tstory\tyes\t",
    "cash.club\t200\t100\tMonday mood\tlikes\tmeme\tno\t",
    "broken\tzero\t100\tNo numbers here\tviews\t\t\t",
]
# The same accounts with their saves: the order by saves is the reverse of the order by views.
SAVED_HEADER = "account\tmedian\tviews\thook\tsaves\tsaves_median"
SAVED = [
    "money.daily\t1000\t5000\tHow much do you really need to save?\t20\t40",
    "cash.club\t200\t100\tShe used to work two jobs\t90\t30",
]


def scratch_dir(test: unittest.TestCase) -> Path:
    path = Path(tempfile.mkdtemp()).resolve()
    test.addCleanup(shutil.rmtree, path)
    return path


def write_tsv(folder: Path, rows: list[str], header: str = HEADER) -> Path:
    path = folder / "collected.tsv"
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


class FormulaTest(unittest.TestCase):
    def test_english_hooks_get_the_english_formulas(self) -> None:
        self.assertEqual(
            multiplier.hook_formulas("How much do you need? 3 numbers", "en"),
            ["number", "question", "you", "pointer"],
        )
        self.assertEqual(multiplier.hook_formulas("Monday mood", "en"), [])

    def test_italian_hooks_get_the_italian_formulas_and_labels(self) -> None:
        hook = "Risparmiare? Pensi a tante rinunce. E invece basta un conto."
        self.assertEqual(multiplier.hook_formulas(hook, "it"), ["question", "contrast"])
        reels = [
            {
                "account": "a",
                "count": 9.0,
                "unit": "views",
                "mult": 9.0,
                "hook": hook,
                "formulas": ["contrast"],
            }
        ]
        text = multiplier.report(reels, "it")
        self.assertIn("## Sopra 3x la mediana del proprio account", text)
        self.assertIn(
            "«Risparmiare? Pensi a tante rinunce. E invece basta un conto.» [contrasto]", text
        )
        self.assertIn("- `contrasto`: 1/1 in cima, 1/1 in fondo", text)


class ReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = scratch_dir(self)
        self.reels = multiplier.read_reels(write_tsv(self.dir, REELS), "en")

    def test_reels_are_ranked_by_multiplier_and_bad_rows_are_skipped(self) -> None:
        self.assertEqual(
            [(r["account"], r["mult"]) for r in self.reels],
            [("money.daily", 5.0), ("cash.club", 4.0), ("money.daily", 0.9), ("cash.club", 0.5)],
        )

    def test_the_report_has_every_section(self) -> None:
        text = multiplier.report(self.reels, "en")
        self.assertTrue(text.startswith("# Swipe file: 4 reels, 2 accounts\n"))
        self.assertIn("> Small sample (4 reels, 2 accounts; at least 30 and 6", text)
        self.assertIn(
            "- 5.0x money.daily (5000 views): «How much do you really need to save?» "
            "[question, you, pointer] https://e/1",
            text,
        )
        self.assertIn(
            "- 4.0x cash.club (800 likes): «She used to work two jobs» [number, story]", text
        )
        self.assertIn("- `question`: 1/1 at the top, 0/1 at the bottom", text)
        self.assertIn("## Type of content\n- story: 1 reels, median multiplier 4.0x", text)
        self.assertIn("## Something moves in the first second\n- yes: 2 reels", text)
        self.assertIn(
            "## Hooks without a formula (1): to read by hand\n- 0.5x cash.club: «Monday mood»", text
        )

    def test_missing_columns_stop_with_their_names(self) -> None:
        path = write_tsv(self.dir, ["a\t1\t2"], header="account\tmediana\tviews")
        with self.assertRaisesRegex(multiplier.Stop, "missing columns: hook, median"):
            multiplier.read_reels(path, "en")


class ProjectTest(unittest.TestCase):
    """The script against a project made by `reelforge init` with the example brand pack."""

    def setUp(self) -> None:
        scratch = scratch_dir(self)
        self.root = scratch / "page"
        self.root.mkdir()
        self.bin = scratch / "bin"
        self.bin.mkdir()
        shim = self.bin / "reelforge"
        shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" -m reelforge "$@"\n')
        shim.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        done = self.run_in(
            self.root,
            sys.executable, "-m", "reelforge", "init", "--language", "en", "--name", "Page",
            "--brand-from", str(ROOT / "examples" / "brand"), "--post-type", "explainer",
        )  # fmt: skip
        self.assertEqual(done.returncode, 0, done.stderr)
        self.tsv = write_tsv(scratch, REELS)

    def run_in(self, cwd: Path, *argv: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            argv, cwd=cwd, env=env or self.env, capture_output=True, text=True, check=False
        )

    def script(self, *argv: str, cwd: Path | None = None, env: dict | None = None):
        return self.run_in(cwd or self.root, sys.executable, str(SCRIPT), *argv, env=env)

    def declare_swipe(self) -> Path:
        brand = self.root / "brand" / "brand.toml"
        text = brand.read_text().replace(
            "[knowledge]\n", '[knowledge]\nswipe = "brand/knowledge/swipe.md"\n'
        )
        brand.write_text(text)
        return self.root / "brand" / "knowledge" / "swipe.md"

    def test_the_report_goes_to_the_swipe_file_in_the_content_language(self) -> None:
        swipe = self.declare_swipe()
        done = self.script(str(self.tsv))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, f"wrote {swipe}\n")
        self.assertTrue(swipe.read_text().startswith("# Swipe file: 4 reels, 2 accounts\n"))

    def test_without_a_declared_swipe_file_it_says_what_to_declare(self) -> None:
        done = self.script(str(self.tsv))
        self.assertEqual(done.returncode, 1)
        self.assertIn('add swipe = "<file>" to the [knowledge] table', done.stderr)
        self.assertFalse((self.root / "brand" / "knowledge" / "swipe.md").exists())

    def test_without_a_project_it_stops_with_the_line_of_reelforge_info(self) -> None:
        elsewhere = scratch_dir(self)
        done = self.script(str(self.tsv), cwd=elsewhere)
        self.assertEqual(done.returncode, 1)
        self.assertTrue(done.stderr.startswith("multiplier: reelforge info: "), done.stderr)
        self.assertIn("reelforge.toml", done.stderr)

    def test_without_a_metric_it_ranks_by_the_main_metric_of_the_page_type(self) -> None:
        # An educational page cares about saves: cash.club wins on saves, money.daily on views.
        tsv = write_tsv(scratch_dir(self), SAVED, header=SAVED_HEADER)
        done = self.script(str(tsv), "--print")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        self.assertIn(
            "## Above 3x the median of their own account\n"
            "- 3.0x cash.club (90 saves): «She used to work two jobs» [number, story]\n\n",
            done.stdout,
        )

    def test_a_promotional_page_ranks_by_its_profile_visits_column(self) -> None:
        settings = self.root / "reelforge.toml"
        settings.write_text(
            settings.read_text().replace('type = "educational"', 'type = "promotional"')
        )
        header = "account\tmedian\tviews\thook\tprofile_visits\tprofile_visits_median"
        # The accounts of SAVED, with their profile visits in place of the saves.
        rows = [
            "money.daily\t1000\t5000\tHow much do you really need to save?\t20\t40",
            "cash.club\t200\t100\tShe used to work two jobs\t90\t30",
        ]
        tsv = write_tsv(scratch_dir(self), rows, header=header)
        done = self.script(str(tsv), "--print")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        self.assertIn(
            "## Above 3x the median of their own account\n"
            "- 3.0x cash.club (90 profile_visits): «She used to work two jobs» [number, story]\n\n",
            done.stdout,
        )

    def test_without_a_column_for_the_main_metric_it_ranks_by_views_and_says_so(self) -> None:
        done = self.script(str(self.tsv), "--print")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            done.stderr,
            "multiplier: no saves and saves_median columns for saves, the main metric of the "
            "page type: ranked by views\n",
        )
        self.assertIn(
            "## Above 3x the median of their own account\n"
            "- 5.0x money.daily (5000 views): «How much do you really need to save?» ",
            done.stdout,
        )

    def test_a_metric_given_by_the_user_wins_over_the_main_metric(self) -> None:
        tsv = write_tsv(scratch_dir(self), SAVED, header=SAVED_HEADER)
        done = self.script(str(tsv), "--print", "--metric", "views")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        self.assertIn(
            "## Above 3x the median of their own account\n"
            "- 5.0x money.daily (5000 views): «How much do you really need to save?» ",
            done.stdout,
        )

    def test_a_metric_given_by_the_user_without_its_columns_stops(self) -> None:
        done = self.script(str(self.tsv), "--print", "--metric", "shares")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(
            done.stderr, f"multiplier: {self.tsv}: missing columns: shares, shares_median\n"
        )
        self.assertEqual(done.stdout, "")

    def test_without_the_project_it_ranks_by_views_and_their_columns_are_required(self) -> None:
        tsv = write_tsv(scratch_dir(self), ["a\t2\tHook"], header="account\tviews\thook")
        done = self.script(str(tsv), "--print", "--language", "en")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stderr, f"multiplier: {tsv}: missing columns: median\n")

    def test_with_language_and_print_reelforge_is_not_needed(self) -> None:
        env = {**os.environ, "PATH": str(Path(sys.executable).parent.parent / "missing")}
        done = self.script(str(self.tsv), "--print", "--language", "it", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(done.stdout.startswith("# Swipe file: 4 reel, 2 account\n"))


class SkillTest(unittest.TestCase):
    def test_the_script_runs_with_the_system_python3(self) -> None:
        # The skill calls python3, which may be 3.9: ruff formats at the engine's Python.
        ast.parse(SCRIPT.read_text(), feature_version=(3, 9))

    def test_the_skill_names_itself_and_runs_its_script_from_the_project(self) -> None:
        front, _, body = SKILL.read_text().removeprefix("---\n").partition("\n---\n")
        fields = dict(line.split(": ", 1) for line in front.splitlines())
        self.assertEqual(fields["name"], "viral")
        self.assertTrue(fields["description"])
        self.assertIn("reelforge info --json", body)
        self.assertIn("scripts/multiplier.py", body)
        for key in ("niche", "accounts", "swipe", "lessons"):
            self.assertIn(f"knowledge.{key}", body)


if __name__ == "__main__":
    unittest.main()
