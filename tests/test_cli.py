"""I comandi del motore (reelforge/cli.py, #410): `reelforge`, senza niente della pubblicazione di
un progetto. Una prova (--esempio) non tocca mai content/ e out/ dei post veri."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from reelforge import cli as engine
from reelforge import states
from reelforge.paths import CONTENT, EXAMPLES, OUT

from .examples import write_post


class ExampleTest(unittest.TestCase):
    def run_render(self, *argv: str) -> list:
        calls = []
        with (
            mock.patch.object(engine, "prepare", lambda *a: calls.append(("prepare", *a))),
            mock.patch.object(engine, "render", lambda *a: calls.append(("render", *a))),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            engine.main(list(argv))
        return calls

    def test_an_example_reads_and_writes_only_in_examples(self) -> None:
        self.assertEqual(
            self.run_render("render", "prova", "--esempio"),
            [("prepare", "prova", EXAMPLES, EXAMPLES), ("render", "prova", EXAMPLES, EXAMPLES)],
        )

    def test_a_real_post_stays_in_content_and_out(self) -> None:
        self.assertEqual(
            self.run_render("render", "00000000001"),
            [("prepare", "00000000001", CONTENT, OUT), ("render", "00000000001", CONTENT, OUT)],
        )

    def test_the_studio_renders_on_the_folders_it_reads(self) -> None:
        # Da un worktree lo studio legge content/ e out/ del checkout principale: la resa lì.
        self.assertEqual(
            self.run_render("render", "00000000001", "--content=/main/content", "--out=/main/out"),
            [
                ("prepare", "00000000001", Path("/main/content"), Path("/main/out")),
                ("render", "00000000001", Path("/main/content"), Path("/main/out")),
            ],
        )

    def test_one_part_renders_alone_and_the_caption_without_the_templates(self) -> None:
        cf = "00000000001"
        self.assertEqual(
            self.run_render("render", cf, "reel"),
            [("prepare", cf, CONTENT, OUT), ("render", cf, CONTENT, OUT, ["reel"])],
        )
        self.assertEqual(
            self.run_render("render", cf, "carosello")[-1],
            ("render", cf, CONTENT, OUT, ["carousel"]),
        )
        self.assertEqual(
            self.run_render("render", cf, "didascalia"), [("render", cf, CONTENT, OUT, ["caption"])]
        )

    def test_check_reads_the_texts_of_an_example_without_touching_the_templates(self) -> None:
        calls = []
        printed = io.StringIO()
        with (
            mock.patch.object(engine, "composed", lambda *a: calls.append(a)),
            mock.patch.object(engine, "prepare", lambda *a: self.fail("check non copia i modelli")),
            contextlib.redirect_stdout(printed),
        ):
            engine.main(["check", "prova", "--esempio"])
        self.assertEqual(calls, [("prova", EXAMPLES)])
        self.assertEqual(printed.getvalue(), "prova: le regole tornano\n")


class SplitCommandLineTest(unittest.TestCase):
    """La riga di comando divisa (#410): il motore conosce solo i suoi comandi; quelli della
    pubblicazione li aggiunge il progetto, che allarga la riga di comando (run, options)."""

    def test_the_engine_does_not_know_the_commands_of_the_publishing(self) -> None:
        for argv in (["queue", "2026-11-20", "2026-11-26"], ["calendar", "2026-11-20"], ["studio"]):
            with self.subTest(argv=argv):
                self.assertFalse(engine.run(argv, CONTENT, OUT))
        with self.assertRaises(SystemExit) as stop:
            engine.main(["studio"])
        self.assertEqual(stop.exception.code, engine.USAGE)

    def test_an_unknown_option_stays_among_the_arguments_for_the_project(self) -> None:
        args, content, out = engine.options(["published", "--pulisci", "--esempio"])
        self.assertEqual((args, content, out), (["published", "--pulisci"], EXAMPLES, EXAMPLES))


class StateCommandTest(unittest.TestCase):
    """`approve` e `mark-published` (#408) su un content/ senza git: spostano e dicono cosa."""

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
            self.run_command("approve", "00000000001"), "00000000001: spostato in approvati/\n"
        )
        self.assertEqual(
            self.run_command("approve", "00000000001"),
            "00000000001: è già in approvati/, niente da fare\n",
        )
        self.assertEqual(
            self.run_command("mark-published", "00000000001"),
            "00000000001: spostato in pubblicati/\n",
        )
        self.assertTrue((self.content / "pubblicati/00000000001").is_dir())

    def test_a_missing_post_stops_with_the_reason(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.run_command("mark-published", "00000000002")
        self.assertTrue(
            stop.exception.code.startswith("00000000002: non c'è in nessuno stato di "),
            stop.exception.code,
        )
        self.assertTrue((self.content / "bozze/00000000001").is_dir())

    def test_an_unsafe_post_id_stops_before_moving_anything(self) -> None:
        # «""» spostava tutta la cartella delle bozze, «..» e «../bozze/x» uscivano dallo stato.
        write_post(self.content, "00000000002", "approvati")
        before = sorted(self.content.rglob("*"))
        for command in ("approve", "mark-published"):
            for name in ("", "..", "../bozze/00000000001"):
                with self.subTest(command=command, name=name):
                    with self.assertRaises(SystemExit) as stop:
                        self.run_command(command, name)
                    self.assertEqual(
                        stop.exception.code,
                        f"«{name}» non è un identificativo di post: serve un nome di cartella di "
                        "lettere, cifre, «.», «_» e «-», che comincia con una lettera o una cifra",
                    )
                    self.assertEqual(sorted(self.content.rglob("*")), before)

    def test_a_move_not_saved_stops_with_a_failure(self) -> None:
        unsaved = states.Move(self.content / "approvati/00000000001", True, "push: rifiutato")
        with (
            mock.patch.object(states, "approve", lambda *a: unsaved),
            self.assertRaises(SystemExit) as stop,
        ):
            self.run_command("approve", "00000000001")
        self.assertEqual(
            stop.exception.code,
            "00000000001: spostato in approvati/, ma non salvato (push: rifiutato): salvalo a mano",
        )
