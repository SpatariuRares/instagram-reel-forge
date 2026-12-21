"""The engine commands (reelforge/cli.py): `reelforge`, with nothing of the publishing of a
project. A trial post (--example) never touches the content/ and out/ of the real posts. The
command names of the first release still work as aliases of the English ones."""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import cli as engine
from reelforge import images, loudness, media_probe, mouths, outfit, provider, states
from reelforge.paths import CONTENT, EXAMPLES, OUT

from .examples import run_cli, work_in, write_post

ROOT = Path(__file__).resolve().parent.parent


class ExampleTest(unittest.TestCase):
    def run_render(self, *argv: str) -> list:
        calls = []
        with (
            mock.patch.object(
                engine, "prepare", lambda *a, formats=(): calls.append(("prepare", *a, *formats))
            ),
            mock.patch.object(engine, "render", lambda *a: calls.append(("render", *a))),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            engine.main(list(argv))
        return calls

    def test_an_example_reads_and_writes_only_in_examples(self) -> None:
        for option in ("--example", "--esempio"):
            with self.subTest(option=option):
                self.assertEqual(
                    self.run_render("render", "trial", option),
                    [
                        ("prepare", "trial", EXAMPLES, EXAMPLES),
                        ("render", "trial", EXAMPLES, EXAMPLES),
                    ],
                )

    def test_a_real_post_stays_in_content_and_out(self) -> None:
        self.assertEqual(
            self.run_render("render", "00000000001"),
            [("prepare", "00000000001", CONTENT, OUT), ("render", "00000000001", CONTENT, OUT)],
        )

    def test_a_tool_renders_on_the_folders_it_reads(self) -> None:
        # From a worktree a tool may read the content/ and out/ of the main checkout: render there.
        self.assertEqual(
            self.run_render("render", "00000000001", "--content=/main/content", "--out=/main/out"),
            [
                ("prepare", "00000000001", Path("/main/content"), Path("/main/out")),
                ("render", "00000000001", Path("/main/content"), Path("/main/out")),
            ],
        )

    def test_one_part_renders_alone_and_the_caption_without_the_templates(self) -> None:
        cf = "00000000001"
        for piece, names in (
            ("reel", ("reel",)),
            ("carousel", ("carousel", "carosello")),
            ("image", ("image", "immagine")),
        ):
            for name in names:
                with self.subTest(part=name):
                    self.assertEqual(
                        self.run_render("render", cf, name),
                        [
                            ("prepare", cf, CONTENT, OUT, piece),
                            ("render", cf, CONTENT, OUT, [piece]),
                        ],
                    )
        for name in ("caption", "didascalia"):
            with self.subTest(part=name):
                self.assertEqual(
                    self.run_render("render", cf, name),
                    [("render", cf, CONTENT, OUT, ["caption"])],
                )

    def test_check_reads_the_texts_of_an_example_without_touching_the_templates(self) -> None:
        calls = []
        printed = io.StringIO()
        with (
            mock.patch.object(engine, "composed", lambda *a: calls.append(a) or {}),
            mock.patch.object(engine.post_formats, "required", lambda *a: calls.append(a)),
            mock.patch.object(engine, "prepare", lambda *a: self.fail("check copies no templates")),
            contextlib.redirect_stdout(printed),
        ):
            engine.main(["check", "trial", "--example"])
        self.assertEqual(calls, [("trial", EXAMPLES), ("trial", EXAMPLES)])
        self.assertEqual(printed.getvalue(), "trial: the rules hold\n")


class AliasTest(unittest.TestCase):
    """The English commands and, for each one renamed, the name of the first release."""

    def run_quietly(self, argv: list[str]) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(engine.run(argv, CONTENT, OUT))

    def test_the_renamed_commands_and_their_old_names(self) -> None:
        self.assertEqual(
            engine.ALIASES,
            {
                "riferimento": "reference",
                "livello": "loudness",
                "illustrazione": "illustration",
                "immagine": "image",
                "espressioni": "expressions",
            },
        )

    def test_loudness_and_its_alias_measure_the_reel(self) -> None:
        for name in ("loudness", "livello"):
            with self.subTest(name=name):
                with (
                    mock.patch.object(media_probe.FFMPEG, "loudness") as measure,
                    mock.patch.object(loudness, "report", return_value="audio"),
                ):
                    self.run_quietly([name, "reel.mp4"])
                measure.assert_called_once_with(Path("reel.mp4"))

    def test_illustration_and_its_alias_draw_the_slide(self) -> None:
        for name in ("illustration", "illustrazione"):
            with self.subTest(name=name):
                with mock.patch.object(images, "illustration") as drawn:
                    self.run_quietly([name, "scissors", "a pair of scissors"])
                drawn.assert_called_once_with("scissors", "a pair of scissors")

    def test_image_and_its_alias_write_in_the_drafts_folder_of_the_kind(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            prompt = Path(folder) / "prompt.txt"
            prompt.write_text("a meme")
            drafts = Path(folder) / "drafts"
            cases = [
                ("image", "sheets", "fogli"),
                ("image", "memes", "meme"),
                ("image", "illustrations", "illustrazioni"),
                ("immagine", "fogli", "fogli"),
                ("immagine", "meme", "meme"),
                ("immagine", "illustrazioni", "illustrazioni"),
            ]
            for command, kind, target in cases:
                with self.subTest(command=command, kind=kind):
                    with (
                        mock.patch.object(images, "drafts", return_value=drafts),
                        mock.patch.object(images, "generate") as drawn,
                    ):
                        self.run_quietly([command, kind, "piano", str(prompt)])
                    drawn.assert_called_once_with("a meme", [], "piano", drafts / target)
            self.assertFalse(engine.run(["image", "posters", "x", str(prompt)], CONTENT, OUT))

    def test_image_commands_take_the_image_provider_of_the_run(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            prompt = Path(folder) / "prompt.txt"
            prompt.write_text("a meme")
            drafts = Path(folder) / "drafts"
            with (
                mock.patch.object(images, "drafts", return_value=drafts),
                mock.patch.object(images, "generate") as drawn,
            ):
                self.run_quietly(["image", "memes", "piano", str(prompt), "--provider=codex"])
            drawn.assert_called_once_with("a meme", [], "piano", drafts / "meme", provider="codex")
        with mock.patch.object(images, "illustration") as drawn:
            self.run_quietly(["illustration", "scissors", "a pair of scissors", "--provider=agy"])
        drawn.assert_called_once_with("scissors", "a pair of scissors", provider="agy")

    def test_the_provider_option_given_twice_stops_in_one_line(self) -> None:
        with (
            mock.patch.object(images, "illustration") as drawn,
            self.assertRaises(SystemExit) as stop,
        ):
            engine.run(
                ["illustration", "scissors", "x", "--provider=agy", "--provider=codex"],
                CONTENT,
                OUT,
            )
        self.assertEqual(stop.exception.code, "--provider=<name> is given twice: give it once")
        drawn.assert_not_called()

    def test_the_provider_option_on_a_command_that_draws_no_image_stops_in_one_line(self) -> None:
        with (
            mock.patch.object(engine, "checked") as checked,
            self.assertRaises(SystemExit) as stop,
        ):
            engine.run(["check", "post", "--provider=agy"], CONTENT, OUT)
        self.assertEqual(
            stop.exception.code,
            "--provider=<name> is only for the commands that draw images: illustration, image",
        )
        checked.assert_not_called()

    def test_expressions_and_its_alias_cut_the_sheet(self) -> None:
        for name in ("expressions", "espressioni"):
            with self.subTest(name=name):
                with mock.patch.object(outfit, "expressions") as cut:
                    self.run_quietly([name, "sheet.png", "base", "1"])
                cut.assert_called_once_with(Path("sheet.png"), "base", 1)

    def test_mouths_cuts_the_mouth_sheet_of_a_pose(self) -> None:
        with mock.patch.object(mouths, "mouths") as cut:
            self.run_quietly(["mouths", "bocche.png", "base", "spiega"])
        cut.assert_called_once_with(Path("bocche.png"), "base", "spiega")

    def test_the_help_of_mouths_is_the_command_list(self) -> None:
        self.assertIn("\n    mouths <sheet> <outfit> <pose>", engine.USAGE)
        self.assertIn("mouths", engine.COMMANDS)

    def test_reference_and_its_alias_rewrite_the_reference(self) -> None:
        for name in ("reference", "riferimento"):
            with self.subTest(name=name):
                with mock.patch.object(engine, "write_reference") as written:
                    self.run_quietly([name])
                written.assert_called_once_with()

    def test_the_usage_names_the_english_commands_and_the_aliases(self) -> None:
        for command in ("reference", "loudness", "illustration", "image", "expressions"):
            with self.subTest(command=command):
                self.assertIn(f"\n    {command} ", engine.USAGE)
        for older in engine.ALIASES:
            with self.subTest(alias=older):
                self.assertIn(older, engine.USAGE)


class SplitCommandLineTest(unittest.TestCase):
    """The split command line: the engine knows only its own commands; those of the publishing
    are added by the project, which extends the command line (run, options)."""

    def test_the_engine_does_not_know_the_commands_of_the_publishing(self) -> None:
        for argv in (["queue", "2026-11-20", "2026-11-26"], ["calendar", "2026-11-20"], ["studio"]):
            with self.subTest(argv=argv):
                self.assertFalse(engine.run(argv, CONTENT, OUT))
        with self.assertRaises(SystemExit) as stop:
            engine.main(["studio"])
        self.assertEqual(stop.exception.code, engine.USAGE)

    def test_an_unknown_option_stays_among_the_arguments_for_the_project(self) -> None:
        args, content, out = engine.options(["published", "--clean", "--example"])
        self.assertEqual((args, content, out), (["published", "--clean"], EXAMPLES, EXAMPLES))


class ProjectWrapperTest(unittest.TestCase):
    WRAPPER = """\
import sys
from reelforge.cli_extension import checked, options, ready, run

ready()
args, content, renders = options(sys.argv[1:])
if not run(args, content, renders):
    match args:
        case ["folders", "--local"]:
            print(content)
            print(renders)
        case ["validate", post]:
            print(checked(post, content))
        case _:
            sys.exit("unknown project command")
"""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.config = self.root / "reelforge.toml"
        shutil.copy(ROOT / "reelforge.toml", self.config)
        shutil.copytree(ROOT / "tests/fixture/brand", self.root / "tests/fixture/brand")

    def invoke(self, *args: str) -> tuple[int, str, str]:
        result = subprocess.run(
            [sys.executable, "-c", self.WRAPPER, *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        return result.returncode, result.stdout, result.stderr

    def test_wrapper_delegates_to_the_engine_and_falls_back_with_resolved_options(self) -> None:
        code, stdout, stderr = self.invoke("info", "--json")
        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual(json.loads(stdout)["page"]["type"], "educational")
        for options, content, renders in (
            ([], self.root / "tests/fixture/content", self.root / "out"),
            (["--example"], self.root / "prove", self.root / "prove"),
            (
                ["--content=first", "--example", "--out=selected", "--content=last"],
                "last",
                "selected",
            ),
        ):
            with self.subTest(options=options):
                self.assertEqual(
                    self.invoke("folders", "--local", *options),
                    (0, f"{content}\n{renders}\n", ""),
                )

    def test_wrapper_reuses_engine_and_project_checks_with_the_same_outcomes(self) -> None:
        shutil.copytree(ROOT / "src/reelforge/examples/explainer", self.root / "posts/trial")
        original = self.config.read_text()
        for command, exit_code, stderr_contains in (
            ([sys.executable, "-c", "assert __import__('sys').argv[1] == 'trial'"], 0, ""),
            (
                [sys.executable, "-c", "raise SystemExit('project rule failed')"],
                1,
                "project rule failed",
            ),
            (["./missing-check"], 3, "missing-check"),
        ):
            with self.subTest(exit_code=exit_code):
                self.config.write_text(
                    original + f"\n[checks]\ncommands = {json.dumps([command])}\n"
                )
                delegated = self.invoke("check", "trial", "--content=posts")
                reused = self.invoke("validate", "trial", "--content=posts")
                self.assertEqual(reused, delegated)
                self.assertEqual(
                    reused[:2], (exit_code, "trial: the rules hold\n" if exit_code == 0 else "")
                )
                if stderr_contains:
                    self.assertIn(stderr_contains, reused[2])
                else:
                    self.assertEqual(reused[2], "")


class StateCommandTest(unittest.TestCase):
    """`approve` and `mark-published` on a content/ without git: they move and say what."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.content = Path(self.tmp.name)
        write_post(self.content, "00000000001", "bozze")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_command(self, *argv: str) -> str:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            engine.main([*argv, f"--content={self.content}"])
        return printed.getvalue()

    def test_approve_then_mark_published_move_the_post_and_say_so(self) -> None:
        self.assertEqual(
            self.run_command("approve", "00000000001"),
            "00000000001: moved to approvati/, not committed: the content folder is not a git repo"
            " of its own, commit it by hand\n",
        )
        self.assertEqual(
            self.run_command("approve", "00000000001"),
            "00000000001: already in approvati/, nothing to do\n",
        )
        self.assertEqual(
            self.run_command("mark-published", "00000000001"),
            "00000000001: moved to pubblicati/, not committed: the content folder is not a git"
            " repo of its own, commit it by hand\n",
        )
        self.assertTrue((self.content / "pubblicati/00000000001").is_dir())

    def test_a_missing_post_stops_with_the_reason(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.run_command("mark-published", "00000000002")
        self.assertTrue(
            stop.exception.code.startswith("00000000002: not in any state of "),
            stop.exception.code,
        )
        self.assertTrue((self.content / "bozze/00000000001").is_dir())

    def test_an_unsafe_post_id_stops_before_moving_anything(self) -> None:
        # «""» moved the whole drafts folder, «..» and «../bozze/x» left the state.
        write_post(self.content, "00000000002", "approvati")
        before = sorted(self.content.rglob("*"))
        for command in ("approve", "mark-published"):
            for name in ("", "..", "../bozze/00000000001"):
                with self.subTest(command=command, name=name):
                    with self.assertRaises(SystemExit) as stop:
                        self.run_command(command, name)
                    self.assertEqual(
                        stop.exception.code,
                        f"«{name}» is not a post identifier: it needs a folder name of letters, "
                        "digits, «.», «_» and «-», starting with a letter or a digit",
                    )
                    self.assertEqual(sorted(self.content.rglob("*")), before)

    def test_a_move_not_saved_stops_with_a_failure(self) -> None:
        unsaved = states.Move(self.content / "approvati/00000000001", True, "push: rejected")
        with (
            mock.patch.object(states, "approve", lambda *a: unsaved),
            self.assertRaises(SystemExit) as stop,
        ):
            self.run_command("approve", "00000000001")
        self.assertEqual(
            stop.exception.code,
            "00000000001: moved to approvati/, but not saved (push: rejected): save it by hand",
        )


class HelpTest(unittest.TestCase):
    """`--help` and `-h`, as the command or its first option, from a folder with no reelforge.toml:
    the command list and exit 0, except for an unknown command, which stops with it; the commands
    that need a project, a help option among their arguments included, still stop on the missing
    configuration."""

    def setUp(self) -> None:
        work_in(self, Path(self.enterContext(tempfile.TemporaryDirectory())).resolve())

    def test_help_prints_the_command_list_and_exits_0(self) -> None:
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                self.assertEqual(run_cli(flag), (engine.USAGE + "\n", 0))

    def test_the_help_of_an_engine_command_is_the_command_list(self) -> None:
        # With the help, hook-check and the older names are engine commands too.
        commands = (
            "check",
            "render",
            "info",
            "fill",
            "facts",
            "approve",
            "handoff",
            "report",
            "hook-check",
            "livello",
        )
        for command in commands:
            for flag in ("--help", "-h"):
                with self.subTest(command=command, flag=flag):
                    self.assertEqual(run_cli(command, flag), (engine.USAGE + "\n", 0))

    def test_init_and_provider_keep_their_own_help(self) -> None:
        printed, code = run_cli("init", "--help")
        self.assertEqual(code, 0)
        self.assertIn("usage:", printed)
        self.assertNotEqual(printed, engine.USAGE + "\n")
        self.assertEqual(run_cli("provider", "--help"), (provider.USAGE + "\n", 0))

    def test_no_arguments_stop_with_the_command_list(self) -> None:
        # In a project: outside one the missing configuration stops it first.
        work_in(self, ROOT)
        self.assertEqual(run_cli(), ("", engine.USAGE))

    def test_an_unknown_command_stops_with_the_command_list_even_with_help(self) -> None:
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                self.assertEqual(run_cli("studio", flag), ("", engine.USAGE))

    def test_a_help_option_after_the_arguments_of_a_command_is_one_of_them(self) -> None:
        # `-h` is the subject of the illustration: the command runs, and needs the project.
        for argv in (["illustration", "scissors", "-h"], ["check", "00000000001", "--help"]):
            with self.subTest(argv=argv):
                printed, code = run_cli(*argv)
                self.assertTrue(str(code).startswith("reelforge.toml is missing"), code)
                self.assertEqual(printed, "")

    def test_a_command_outside_a_project_stops_on_the_missing_configuration(self) -> None:
        printed, code = run_cli("check", "00000000001")
        self.assertTrue(str(code).startswith("reelforge.toml is missing"), code)
        self.assertNotIn("\n", str(code))
        self.assertEqual(printed, "")

    def test_the_command_list_documents_help(self) -> None:
        self.assertIn("--help", engine.USAGE)
        self.assertIn("handoff <post> [--json]", engine.USAGE)
        self.assertIn("handoff --approved [--json]", engine.USAGE)
        self.assertIn("report [checkpoint] [--json]", engine.USAGE)

    def test_help_documents_configured_formats_and_the_single_image_render_piece(self) -> None:
        printed, code = run_cli("--help")
        self.assertEqual(code, 0, code)
        self.assertRegex(printed, r"fill <name>.*page\.formats.*reel, carousel, image")
        self.assertRegex(printed, r"render <name>.*page\.formats")
        self.assertIn("render <name> reel|carousel|image|caption", printed)
        self.assertIn("refresh handoff.json", printed)
        self.assertIn("immagine = image", printed)
