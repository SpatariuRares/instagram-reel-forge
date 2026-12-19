"""The post-structure contract (contract/): the files a publishing app such as Studio reads without
importing the engine. Every rule of the contract is checked against the engine code that applies
it, and the record the engine writes is compared with the example, so the two cannot drift apart."""

import json
import re
import socket
import unittest
from pathlib import Path
from unittest import mock

from reelforge import config, post_formats, publication
from reelforge.facts import POST_ID
from reelforge.page_types import FORMATS

from .examples import run_cli
from .test_handoff import HandoffProjectTest

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "contract"
EXAMPLE = CONTRACT / "example" / "content"


def load(name: str) -> dict:
    return json.loads((CONTRACT / name).read_text())


def anchored(pattern: re.Pattern) -> str:
    return f"^{pattern.pattern}$"


class ContractFilesTest(unittest.TestCase):
    def test_every_json_file_parses_and_the_top_level_files_carry_the_version(self) -> None:
        files = sorted(CONTRACT.rglob("*.json"))
        self.assertTrue(files)
        for file in files:
            with self.subTest(file=file.relative_to(CONTRACT)):
                data = json.loads(file.read_text())
                if file.parent == CONTRACT and not file.name.endswith(".schema.json"):
                    self.assertEqual(data["contract_version"], 1)

    def test_no_json_file_has_absolute_paths_or_private_data(self) -> None:
        for file in sorted(CONTRACT.rglob("*.json")):
            text = file.read_text()
            with self.subTest(file=file.relative_to(CONTRACT)):
                self.assertNotRegex(text, r'"/(?:Users|home|private|tmp)/')
                self.assertNotRegex(text, r"[A-Za-z]:\\\\")
                self.assertNotIn("@gmail.", text)
                self.assertNotRegex(text, r"(?i)token|secret|api[_-]?key")


class LayoutTest(unittest.TestCase):
    def test_the_states_and_the_post_identifier_are_those_of_the_engine(self) -> None:
        layout = load("layout.json")
        self.assertEqual(list(layout["states"]), list(config.STATES))
        for key, state in layout["states"].items():
            self.assertEqual(state["default_folder"], key)
        self.assertEqual(layout["post_id_pattern"], anchored(POST_ID))
        self.assertEqual(layout["not_date_sources"], ["handoff.json", "delivery.json"])


class SchemaTest(unittest.TestCase):
    def test_the_copy_schema_names_the_engine_formats(self) -> None:
        formats = load("copy.schema.json")["properties"]["formats"]
        self.assertEqual(formats["items"]["enum"], list(FORMATS))
        self.assertEqual(formats["minItems"], 1)
        self.assertTrue(formats["uniqueItems"])

    def test_the_publication_schema_follows_the_record_checks(self) -> None:
        schema = load("publication.schema.json")
        fields = schema["properties"]
        self.assertEqual(schema["required"], ["url", "date", "account", "formats"])
        self.assertEqual(fields["account"]["pattern"], anchored(publication.ACCOUNT))
        self.assertEqual(fields["date"]["pattern"], anchored(publication.DAY))
        self.assertEqual(fields["formats"]["items"]["enum"], list(FORMATS))


class FormatCasesTest(unittest.TestCase):
    def test_each_case_gives_the_formats_or_the_error_of_the_engine(self) -> None:
        cases = load("formats.json")["cases"]
        self.assertTrue(any("error" in case for case in cases))
        for case in cases:
            with self.subTest(case=case["name"]):
                page = tuple(case["page_formats"])
                if "error" in case:
                    with self.assertRaises(post_formats.FormatsError):
                        post_formats.of(case["copy"], page)
                else:
                    self.assertEqual(post_formats.of(case["copy"], page), tuple(case["formats"]))


class PublicationCasesTest(unittest.TestCase):
    def test_valid_records_pass_every_check_unchanged(self) -> None:
        for record in load("publications.json")["valid"]:
            with self.subTest(url=record["url"]):
                self.assertEqual(publication.canonical(record["url"]), record["url"])
                self.assertEqual(publication.day_of(record["date"]), record["date"])
                self.assertEqual(publication.account_of(record["account"]), record["account"])
                self.assertEqual(
                    post_formats.of({"formats": record["formats"]}), tuple(record["formats"])
                )

    def test_invalid_records_fail_the_check_they_name(self) -> None:
        checks = {
            "url": publication.canonical,
            "date": publication.day_of,
            "account": publication.account_of,
        }
        for case in load("publications.json")["invalid"]:
            field = case["field"]
            with self.subTest(case=case["because"]):
                value = case["record"][field]
                if field == "formats":
                    with self.assertRaises(post_formats.FormatsError):
                        post_formats.of({"formats": value})
                else:
                    with self.assertRaises(publication.PublicationError):
                        checks[field](value)


class ExampleTreeTest(unittest.TestCase):
    def test_every_post_folder_follows_the_layout(self) -> None:
        states = load("layout.json")["states"]
        self.assertEqual(sorted(p.name for p in EXAMPLE.iterdir()), sorted(states))
        posts = [post for state in EXAMPLE.iterdir() for post in state.iterdir()]
        self.assertTrue(posts)
        for post in posts:
            with self.subTest(post=f"{post.parent.name}/{post.name}"):
                self.assertTrue(POST_ID.fullmatch(post.name))
                post_formats.of_folder(post)
                for unsure in ("handoff.json", "delivery.json"):
                    self.assertFalse((post / unsure).exists())
                record = publication.read(post)
                if post.parent.name != "published":
                    self.assertIsNone(record)
                elif record is not None:
                    self.assertEqual(publication.canonical(record["url"]), record["url"])
                    publication.day_of(record["date"])


class RecordMatchesExampleTest(HandoffProjectTest):
    """`reelforge record` writes exactly the publication.json of the example."""

    def test_the_engine_writes_the_example_record(self) -> None:
        folder = EXAMPLE / "published" / "2026-12-20-example-image"
        expected = json.loads((folder / "publication.json").read_text())
        self.write_config(formats=("reel", "carousel", "image"))
        refuse = mock.patch.object(
            socket.socket, "connect", lambda *a: self.fail("record opened a connection")
        )
        refuse.start()
        self.addCleanup(refuse.stop)
        self.write_explainer(folder.name, slide_count=2, formats=expected["formats"])
        config.project.cache_clear()
        _, code = run_cli(
            "record",
            folder.name,
            "--url",
            expected["url"],
            "--date",
            expected["date"],
            f"--account={expected['account']}",
        )
        self.assertEqual(code, 0, code)
        written = self.root / "content" / "published" / folder.name / "publication.json"
        self.assertEqual(written.read_bytes(), (folder / "publication.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
