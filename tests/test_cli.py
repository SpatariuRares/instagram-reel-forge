"""I comandi di build.py, la porta d'ingresso di Auxio (#410): quelli del motore
(auxio_social/cli.py), quelli della pubblicazione (publishing/cli.py) e `check` con le ore del
calendario. Una prova (--esempio) non tocca mai content/ e out/ dei post veri."""

import contextlib
import io
import tempfile
import unittest
from datetime import date, time
from pathlib import Path
from unittest import mock

import build
from auxio_social import cli as engine
from auxio_social import states
from auxio_social.paths import CONTENT, EXAMPLES, OUT
from publishing import cli as publishing
from publishing.bucket import StoreError

from .examples import write_post


class ExampleTest(unittest.TestCase):
    def run_render(self, *argv: str) -> list:
        calls = []
        with (
            mock.patch.object(engine, "prepare", lambda *a: calls.append(("prepare", *a))),
            mock.patch.object(engine, "render", lambda *a: calls.append(("render", *a))),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            build.main(list(argv))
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
        with (
            mock.patch.object(engine, "composed", lambda *a: calls.append(a)),
            mock.patch.object(build, "check_times", lambda *a: calls.append(("times", *a))),
            mock.patch.object(engine, "prepare", lambda *a: self.fail("check non copia i modelli")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            build.main(["check", "prova", "--esempio"])
        self.assertEqual(calls, [("prova", EXAMPLES), ("times", "prova", EXAMPLES)])

    def test_check_also_reads_the_times_of_the_post_in_the_calendar(self) -> None:
        calls = []
        with (
            mock.patch.object(engine, "composed", lambda *a: None),
            mock.patch.object(build, "check_times", lambda *a: calls.append(a)),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            build.main(["check", "00000000001"])
        self.assertEqual(calls, [("00000000001", CONTENT)])


class SplitCommandLineTest(unittest.TestCase):
    """La riga di comando divisa (#410): il motore conosce solo i suoi comandi, la pubblicazione
    solo i suoi; build.py li ha tutti."""

    def test_the_engine_does_not_know_the_commands_of_the_publishing(self) -> None:
        for argv in (["queue", "2026-11-20", "2026-11-26"], ["calendar", "2026-11-20"], ["studio"]):
            with self.subTest(argv=argv):
                self.assertFalse(engine.run(argv, CONTENT, OUT))
        with self.assertRaises(SystemExit) as stop:
            engine.main(["studio"])
        self.assertEqual(stop.exception.code, engine.USAGE)

    def test_the_publishing_does_not_know_the_commands_of_the_engine(self) -> None:
        for argv in (["fill", "prova"], ["check", "prova"], ["approve", "prova"], ["sync"]):
            with self.subTest(argv=argv):
                self.assertFalse(publishing.run(argv, OUT))

    def test_the_engine_checks_a_post_without_the_calendar(self) -> None:
        calls = []
        printed = io.StringIO()
        with (
            mock.patch.object(engine, "composed", lambda *a: calls.append(a)),
            mock.patch.object(build, "check_times", lambda *a: self.fail("niente calendario")),
            contextlib.redirect_stdout(printed),
        ):
            engine.main(["check", "prova", "--esempio"])
        self.assertEqual(calls, [("prova", EXAMPLES)])
        self.assertEqual(printed.getvalue(), "prova: le regole tornano\n")

    def test_an_unknown_command_of_auxio_prints_all_the_commands(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            build.main(["nessuno"])
        self.assertEqual(stop.exception.code, build.__doc__)


class QueueCommandTest(unittest.TestCase):
    def test_queue_reads_the_two_days(self) -> None:
        calls = []
        with mock.patch.object(publishing, "write_queue", lambda *a: calls.append(a)):
            build.main(["queue", "2026-11-20", "2026-11-26"])
        self.assertEqual(calls, [(date(2026, 11, 20), date(2026, 11, 26))])

    def test_queue_stops_on_a_day_that_is_not_a_date(self) -> None:
        with (
            mock.patch.object(publishing, "write_queue", lambda *a: self.fail("niente coda")),
            self.assertRaises(SystemExit) as stop,
        ):
            build.main(["queue", "20/11", "2026-11-26"])
        self.assertIn("scrivi le due date", str(stop.exception.code))

    def test_queue_of_a_post_without_its_hour_asks_for_the_hour_not_for_dates(self) -> None:
        with (
            mock.patch.object(publishing, "write_queue", lambda *a: self.fail("niente coda")),
            self.assertRaises(SystemExit) as stop,
        ):
            build.main(["queue", "00000000001", "2026-11-25"])
        self.assertIn("manca l'ora", str(stop.exception.code))
        self.assertNotIn("le due date", str(stop.exception.code))

    def test_plan_stops_on_a_day_that_is_not_a_date(self) -> None:
        with (
            mock.patch.object(publishing, "write_plan", lambda *a: self.fail("niente piano")),
            self.assertRaises(SystemExit) as stop,
        ):
            build.main(["plan", "2026-11-13", "26/11"])
        self.assertIn("scrivi le due date", str(stop.exception.code))

    def test_queue_of_a_post_reads_the_day_and_the_hours_of_reel_and_carousel(self) -> None:
        calls = []
        with mock.patch.object(publishing, "write_off_calendar", lambda *a: calls.append(a)):
            build.main(["queue", "00000000001", "2026-11-25", "13:00", "20:15"])
            build.main(["queue", "cos-e-una-startup", "2026-11-25", "09:00"])
        self.assertEqual(
            calls,
            [
                ("00000000001", date(2026, 11, 25), (time(13, 0), time(20, 15))),
                ("cos-e-una-startup", date(2026, 11, 25), (time(9, 0),)),
            ],
        )

    def test_queue_of_a_post_stops_on_an_hour_that_is_not_an_hour(self) -> None:
        with (
            mock.patch.object(
                publishing, "write_off_calendar", lambda *a: self.fail("niente coda")
            ),
            self.assertRaises(SystemExit) as stop,
        ):
            build.main(["queue", "00000000001", "2026-11-25", "13", "20:15"])
        self.assertIn("scrivi il giorno come 2026-11-25 e le ore come 12:30", stop.exception.code)


class PublishedCommandTest(unittest.TestCase):
    def run_published(self, *argv: str) -> list:
        calls = []
        with mock.patch.object(publishing, "check_published", lambda *a, **k: calls.append((a, k))):
            build.main(["published", *argv])
        return calls

    def test_published_reads_one_day_or_two_and_cleans_only_on_request(self) -> None:
        day, other = date(2026, 11, 20), date(2026, 11, 22)
        self.assertEqual(self.run_published("2026-11-20"), [((day, day), {"cleanup": False})])
        self.assertEqual(
            self.run_published("2026-11-20", "2026-11-22", "--pulisci"),
            [((day, other), {"cleanup": True})],
        )

    def test_published_without_days_reads_yesterday(self) -> None:
        [((first, last), _)] = self.run_published()
        self.assertEqual(first, last)
        self.assertEqual(first, publishing.yesterday())

    def test_published_stops_on_a_day_that_is_not_a_date(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.run_published("ieri")
        self.assertIn("scrivi i giorni come 2026-11-20", str(stop.exception.code))


class StoreErrorTest(unittest.TestCase):
    """R2 che rifiuta o non risponde: queue e published si fermano col codice di R2, senza
    traceback né credenziali."""

    @staticmethod
    def refused(*_, **__) -> None:
        raise StoreError("AccessDenied")

    def test_queue_and_published_stop_with_the_code_of_r2(self) -> None:
        commands = [
            ("write_queue", ["queue", "2026-11-20", "2026-11-26"]),
            ("write_off_calendar", ["queue", "00000000001", "2026-11-25", "13:00"]),
            ("check_published", ["published", "2026-11-20", "--pulisci"]),
        ]
        for name, argv in commands:
            with (
                self.subTest(argv=argv),
                mock.patch.object(publishing, name, self.refused),
                self.assertRaises(SystemExit) as stop,
            ):
                build.main(argv)
            self.assertEqual(
                stop.exception.code,
                "R2 ha rifiutato la richiesta o non risponde (AccessDenied): controlla le chiavi "
                "R2_* e i bucket nel .env della root (ADR-0013), poi rilancia",
            )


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
            build.main([*argv, f"--content={self.content}"])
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
