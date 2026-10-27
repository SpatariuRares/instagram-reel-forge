"""I comandi di build.py: una prova (--esempio) non tocca mai content/ e out/ dei post veri."""

import contextlib
import io
import unittest
from unittest import mock

import build
from auxio_social.paths import CONTENT, EXAMPLES, OUT


class ExampleTest(unittest.TestCase):
    def run_render(self, *argv: str) -> list:
        calls = []
        with (
            mock.patch.object(build, "prepare", lambda *a: calls.append(("prepare", *a))),
            mock.patch.object(build, "render", lambda *a: calls.append(("render", *a))),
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

    def test_check_reads_the_texts_of_an_example_without_touching_the_templates(self) -> None:
        calls = []
        with (
            mock.patch.object(build, "composed", lambda *a: calls.append(a)),
            mock.patch.object(build, "prepare", lambda *a: self.fail("check non copia i modelli")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            build.main(["check", "prova", "--esempio"])
        self.assertEqual(calls, [("prova", EXAMPLES)])
