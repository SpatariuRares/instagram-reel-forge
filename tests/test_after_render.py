"""Checks after the render (`[checks] after_render` in reelforge.toml): once `reelforge render`
has written the media of a post, every declared command runs in order from the project root
without a shell, with the rendered folder of the post appended; a failing one stops the render."""

import contextlib
import io
import json
import subprocess
import sys
import textwrap
from unittest import mock

from reelforge import checks, config

from .examples import run_cli
from .test_delivery import JpegRenderer
from .test_handoff import HandoffProjectTest

# The real subprocess.run, before HandoffProjectTest replaces it with one that fails the test.
REAL_RUN = subprocess.run


class AfterRenderTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        self.write_config(formats=("carousel",))
        JpegRenderer.captures = []
        patch = mock.patch.dict("reelforge.renderer.ADAPTERS", {"hyperframes": JpegRenderer})
        patch.start()
        self.addCleanup(patch.stop)
        self.write_explainer("skydive", slide_count=7, formats=["carousel"])
        (self.root / "content/drafts/skydive/logos").mkdir()
        (self.root / "content/drafts/skydive/logos/openai.com.png").write_bytes(b"logo one")
        self.folder = self.root / "out" / "skydive"
        self.log = self.root / "runs.jsonl"
        self.enterContext(mock.patch("subprocess.run", REAL_RUN))

    def declare(self, *commands: list[str], before: list[list[str]] | None = None) -> None:
        toml = self.root / "reelforge.toml"
        lines = ["[checks]", f"after_render = {json.dumps(list(commands))}"]
        if before is not None:
            lines.append(f"commands = {json.dumps(before)}")
        toml.write_text(toml.read_text() + "\n" + "\n".join(lines) + "\n")
        config.project.cache_clear()

    def script(self, name: str, *, fail: str | None = None) -> list[str]:
        """A check command that logs its name, folder and arguments, then fails with `fail`."""
        code = f"""\
            import json, os, sys
            from pathlib import Path
            with open({str(self.log)!r}, "a") as handle:
                slides = sorted(p.name for p in Path(sys.argv[-1]).glob("post-*.jpg"))
                handle.write(json.dumps([{name!r}, os.getcwd(), sys.argv[1:], slides]) + "\\n")
            """
        if fail is not None:
            code += f"    sys.exit({fail!r})\n"
        (self.root / name).write_text(textwrap.dedent(code))
        return [sys.executable, name]

    def runs(self) -> list[list[object]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def render(self, *args: str) -> tuple[str, object, str]:
        """The last line printed (the rendered folder, once done), the exit code and stderr."""
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            printed, code = run_cli("render", "skydive", *args)
        return printed.splitlines()[-1], code, errors.getvalue()

    def test_after_render_checks_run_in_order_with_the_rendered_folder(self) -> None:
        self.declare([*self.script("first.py"), "--strict"], self.script("second.py"))
        printed, code, _ = self.render()
        self.assertEqual((printed, code), (str(self.folder), 0))
        slides = [f"post-{n}.jpg" for n in range(1, 10)]
        self.assertEqual(
            self.runs(),
            [
                ["first.py", str(self.root), ["--strict", str(self.folder)], slides],
                ["second.py", str(self.root), [str(self.folder)], slides],
            ],
        )

    def test_a_failing_check_stops_the_render_with_its_output_and_keeps_the_files(self) -> None:
        self.declare(
            self.script("layout.py", fail="slide 3: the title passes the slide edge"),
            self.script("second.py"),
        )
        printed, code, _ = self.render()
        self.assertEqual(
            code,
            "skydive: checks after the render failed:\n"
            f"{sys.executable} layout.py {self.folder}:\n"
            "slide 3: the title passes the slide edge",
        )
        self.assertNotEqual(printed, str(self.folder))
        # Every check runs, and the render stays on disk to look at.
        self.assertEqual([run[0] for run in self.runs()], ["layout.py", "second.py"])
        self.assertTrue((self.folder / "post-1.jpg").is_file())

    def test_a_check_that_cannot_start_stops_the_render_with_exit_3(self) -> None:
        self.declare([str(self.root / "missing-tool")])
        printed, code, errors = self.render()
        self.assertEqual(code, checks.UNAVAILABLE)
        self.assertNotEqual(printed, str(self.folder))
        self.assertTrue(
            errors.startswith("skydive: checks after the render could not run:\n"), errors
        )

    def test_a_caption_only_render_runs_no_check(self) -> None:
        self.declare(self.script("layout.py", fail="never"))
        printed, code, _ = self.render("caption")
        self.assertEqual((printed, code), (str(self.folder), 0))
        self.assertEqual(self.runs(), [])

    def test_a_piece_render_runs_the_checks_too(self) -> None:
        self.declare(self.script("layout.py"))
        _, code, _ = self.render("carousel")
        self.assertEqual(code, 0)
        self.assertEqual([run[0] for run in self.runs()], ["layout.py"])

    def test_check_runs_the_commands_but_not_the_after_render_ones(self) -> None:
        self.declare(self.script("layout.py"), before=[self.script("rules.py")])
        printed, code = run_cli("check", "skydive")
        self.assertEqual((printed, code), ("skydive: the rules hold\n", 0))
        self.assertEqual([run[0] for run in self.runs()], ["rules.py"])
