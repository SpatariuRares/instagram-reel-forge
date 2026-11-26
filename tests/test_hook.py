"""The check hook of the Claude Code plugin (hooks/check-post.sh and reelforge/hook.py, #413): the
script runs as Claude Code runs it, with a PostToolUse payload on stdin and a `reelforge` on PATH
that is this engine. The temporary project declares folder and state names different from the
test project's, so the hook can only find them in its reelforge.toml."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import checks, hook

from .examples import name_fake_modules, write_fake_modules

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "hooks" / "check-post.sh"
BRAND = ROOT / "tests" / "fixture" / "brand"
# An explainer post (reelforge/examples/): the engine's model, whatever the brand pack declares.
EXPLAINER = ROOT / "src" / "reelforge" / "examples" / "spiegazione"
POST = "prova"

CONFIG = """\
[folders]
content = "{content}"
renders = "rese"
examples = "prove"
brand = "marca"

[states]
drafts = "da-rivedere"
approved = "pronti"
published = "usciti"

[page]
type = "educational"
language = "it"
formats = ["reel", "carousel"]
"""


class HookTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, scratch)
        self.root = scratch / "progetto"
        self.root.mkdir()
        # The test brand pack, with absolute paths: they are relative to the project root.
        pack = self.root / "marca"
        pack.mkdir()
        toml = (BRAND / "brand.toml").read_text().replace('"tests/', f'"{ROOT}/tests/')
        (pack / "brand.toml").write_text(toml)
        shutil.copy(BRAND / "voce.md", pack)
        self.write_config("testi")
        # A `reelforge` on PATH that runs this engine and logs its arguments.
        self.bin = scratch / "bin"
        self.bin.mkdir()
        self.log = scratch / "calls.log"
        shim = self.bin / "reelforge"
        shim.write_text(
            f'#!/bin/sh\necho "$@" >> "{self.log}"\nexec "{sys.executable}" -m reelforge "$@"\n'
        )
        shim.chmod(0o755)
        # Claude Code may run the hook anywhere: never from the project, here.
        self.elsewhere = scratch / "altrove"
        self.elsewhere.mkdir()

    def write_config(self, content: str, extra: str = "") -> None:
        (self.root / "reelforge.toml").write_text(CONFIG.format(content=content) + extra)

    def add_post(self, folder: Path, caption: str | None = None) -> Path:
        """The explainer post in `folder`; with `caption`, that caption in copy.json."""
        shutil.copytree(EXPLAINER, folder)
        copy = folder / "copy.json"
        if caption is not None:
            text = json.loads(copy.read_text())
            copy.write_text(json.dumps(text | {"caption": caption}, ensure_ascii=False))
        return copy

    def broken(self, folder: Path) -> Path:
        """A post whose caption is longer than Instagram allows."""
        return self.add_post(folder, "Troppo lunga. " * 200)

    def hook(
        self, file: Path | str, path: str | None = None, cwd: Path | None = None
    ) -> subprocess.CompletedProcess:
        payload = {
            "hook_event_name": "PostToolUse",
            "tool_name": "Write",
            "cwd": str(cwd or self.root),
            "tool_input": {"file_path": str(file), "content": "{}"},
        }
        return subprocess.run(
            ["bash", str(HOOK)],
            input=json.dumps(payload),
            cwd=self.elsewhere,
            env={"PATH": path or f"{self.bin}:/usr/bin:/bin", "HOME": str(self.elsewhere)},
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def assertSilent(self, done: subprocess.CompletedProcess) -> None:
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_a_valid_post_in_a_declared_state_is_checked_silently(self) -> None:
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        self.assertSilent(self.hook(copy))
        self.assertEqual(self.calls(), ["hook-check"])

    def test_a_text_breaking_a_rule_returns_the_error_to_the_writer(self) -> None:
        copy = self.broken(self.root / "testi" / "pronti" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stdout, "")
        self.assertIn(f"{POST}: {copy} breaks the content rules", done.stderr)
        self.assertIn(f"`reelforge check {POST}`", done.stderr)
        self.assertIn("more than 2200", done.stderr)

    def test_editing_the_facts_checks_the_post_too(self) -> None:
        copy = self.broken(self.root / "testi" / "usciti" / POST)
        self.assertEqual(self.hook(copy.parent / "facts.json").returncode, 2)

    def test_an_example_is_checked_among_the_examples(self) -> None:
        copy = self.broken(self.root / "prove" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertIn(f"`reelforge check {POST} --example`", done.stderr)

    def test_a_file_outside_the_declared_folders_runs_nothing(self) -> None:
        for folder in (
            self.root / "altro" / POST,
            # A state the configuration does not declare.
            self.root / "testi" / "bozze" / POST,
            # Deeper than a post folder.
            self.root / "testi" / "da-rivedere" / POST / "vecchio",
        ):
            with self.subTest(folder=folder.relative_to(self.root)):
                self.assertSilent(self.hook(self.broken(folder)))

    def test_a_project_without_reelforge_toml_runs_nothing(self) -> None:
        copy = self.broken(self.elsewhere / "testi" / "da-rivedere" / POST)
        self.assertSilent(self.hook(copy, cwd=self.elsewhere))

    def test_other_files_never_reach_reelforge(self) -> None:
        copy = self.broken(self.root / "testi" / "da-rivedere" / POST)
        self.assertSilent(self.hook(copy.parent / "note.md"))
        self.assertEqual(self.calls(), [])

    def test_facts_without_copy_have_nothing_to_check_yet(self) -> None:
        folder = self.root / "testi" / "da-rivedere" / POST
        folder.mkdir(parents=True)
        (folder / "facts.json").write_text("{}")
        self.assertSilent(self.hook(folder / "facts.json"))

    def test_a_relative_path_is_read_from_the_session_folder(self) -> None:
        self.broken(self.root / "testi" / "da-rivedere" / POST)
        done = self.hook(f"testi/da-rivedere/{POST}/copy.json")
        self.assertEqual(done.returncode, 2, done.stderr)

    def test_content_outside_the_project_is_found_from_the_session_folder(self) -> None:
        # Content in its own repo, linked into the project: the edited path may be the real one.
        content = self.elsewhere / "contenuti"
        self.write_config(str(content))
        copy = self.broken(content / "da-rivedere" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("more than 2200", done.stderr)

    def test_the_brand_pack_modules_load_from_python_path(self) -> None:
        # Neither on PATH nor in the engine's environment: only in a folder of the project, which
        # is not the folder the check runs from.
        write_fake_modules(self.root / "moduli")
        name_fake_modules(self.root / "marca")
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertIn("a module that cannot be imported", done.stderr)
        (self.root / "reelforge.toml").write_text(
            'python_path = ["moduli"]\n\n' + CONFIG.format(content="testi")
        )
        self.assertSilent(self.hook(copy))
        broken = self.add_post(self.root / "testi" / "pronti" / "vietato", "Un post vietato.")
        done = self.hook(broken)
        self.assertEqual(done.returncode, 2)
        self.assertIn("fakepack.rules: no «vietato»", done.stderr)

    def test_a_module_in_the_project_root_needs_python_path_too(self) -> None:
        # The check runs from the project root: the hook loads the modules as the command does,
        # so that folder is not on the module path unless python_path lists it.
        write_fake_modules(self.root)
        name_fake_modules(self.root / "marca")
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertIn("«fakepack.cover», a module that cannot be imported", done.stderr)
        (self.root / "reelforge.toml").write_text(
            'python_path = ["."]\n\n' + CONFIG.format(content="testi")
        )
        self.assertSilent(self.hook(copy))

    def test_a_broken_configuration_is_reported(self) -> None:
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        (self.root / "reelforge.toml").write_text("[folders\n")
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertIn("not valid TOML", done.stderr)

    def test_without_reelforge_on_path_the_hook_says_how_to_install_it(self) -> None:
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        done = self.hook(copy, path="/usr/bin:/bin")
        self.assertEqual(done.returncode, 2)
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        self.assertIn("reelforge command is not on PATH", done.stderr)
        repository = "git+https://github.com/SpatariuRares/instagram-reel-forge"
        self.assertIn(f"uv tool install {repository}@v{version}", done.stderr)

    def test_passing_declared_check_stays_silent(self) -> None:
        script = self.root / "ok_check.py"
        script.write_text(f"import sys\nassert sys.argv[1] == {POST!r}\n")
        commands = json.dumps([[sys.executable, "ok_check.py"]])
        self.write_config("testi", f"\n[checks]\ncommands = {commands}\n")
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        self.assertSilent(self.hook(copy))

    def test_failing_declared_check_blocks_with_its_output(self) -> None:
        script = self.root / "calendar_check.py"
        script.write_text(
            "import sys\nprint('calendar slot conflict', file=sys.stderr)\nsys.exit(1)\n"
        )
        commands = json.dumps([[sys.executable, "calendar_check.py"]])
        self.write_config("testi", f"\n[checks]\ncommands = {commands}\n")
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stdout, "")
        self.assertIn(f"{POST}: {copy} breaks the content rules", done.stderr)
        self.assertIn("calendar slot conflict", done.stderr)

    def test_broken_post_skips_declared_checks_in_hook(self) -> None:
        marker = self.root / "ran.txt"
        script = self.root / "never_run.py"
        script.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\n")
        commands = json.dumps([[sys.executable, "never_run.py"]])
        self.write_config("testi", f"\n[checks]\ncommands = {commands}\n")
        copy = self.broken(self.root / "testi" / "da-rivedere" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertIn("more than 2200", done.stderr)
        self.assertFalse(marker.exists())

    def test_multiple_failing_declared_checks_all_run_and_block(self) -> None:
        (self.root / "fail_one.py").write_text(
            "import sys\nprint('first check failed')\nsys.exit(1)\n"
        )
        (self.root / "fail_two.py").write_text(
            "import sys\nprint('second check failed', file=sys.stderr)\nsys.exit(1)\n"
        )
        commands = json.dumps([[sys.executable, "fail_one.py"], [sys.executable, "fail_two.py"]])
        self.write_config("testi", f"\n[checks]\ncommands = {commands}\n")
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertIn("first check failed", done.stderr)
        self.assertIn("second check failed", done.stderr)

    def test_an_unstartable_declared_check_reports_without_blocking(self) -> None:
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        self.write_config(
            "testi", f"\n[checks]\ncommands = {json.dumps([['no-such-reelforge-check-binary']])}\n"
        )
        done = self.hook(copy)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stdout, "")
        self.assertIn("extra checks did not run", done.stderr)
        self.assertIn("no-such-reelforge-check-binary", done.stderr)

        script = self.root / "not_exec.sh"
        script.write_text("#!/bin/sh\nexit 0\n")
        script.chmod(0o644)
        self.write_config("testi", f"\n[checks]\ncommands = {json.dumps([['./not_exec.sh']])}\n")
        not_exec = self.hook(copy)
        self.assertEqual(not_exec.returncode, 0)
        self.assertEqual(not_exec.stdout, "")
        self.assertIn("extra checks did not run", not_exec.stderr)
        self.assertIn("./not_exec.sh", not_exec.stderr)

    def test_a_timed_out_declared_check_reports_without_blocking(self) -> None:
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        payload = json.dumps({"cwd": str(self.root), "tool_input": {"file_path": str(copy)}})
        stderr = io.StringIO()
        timed_out = subprocess.CompletedProcess(
            args=["python3", "-P", "-m", "reelforge", "check", POST],
            returncode=checks.UNAVAILABLE,
            stdout="",
            stderr=f"{POST}: project checks could not run:\ncheck did not finish in 30 s",
        )
        with mock.patch.object(hook.subprocess, "run", return_value=timed_out):
            code = hook.run(payload, stderr)
        self.assertEqual(code, 0)
        self.assertIn("extra checks did not run", stderr.getvalue())
        self.assertIn("did not finish in 30 s", stderr.getvalue())

    def test_unstartable_and_failing_declared_checks_still_block(self) -> None:
        (self.root / "failing.py").write_text(
            "import sys\nprint('failing check problem', file=sys.stderr)\nsys.exit(1)\n"
        )
        commands = json.dumps([["no-such-reelforge-check-binary"], [sys.executable, "failing.py"]])
        self.write_config("testi", f"\n[checks]\ncommands = {commands}\n")
        copy = self.add_post(self.root / "testi" / "da-rivedere" / POST)
        done = self.hook(copy)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stdout, "")
        self.assertIn("no-such-reelforge-check-binary", done.stderr)
        self.assertIn("failing check problem", done.stderr)

    def test_the_script_is_executable(self) -> None:
        self.assertTrue(os.access(HOOK, os.X_OK))
