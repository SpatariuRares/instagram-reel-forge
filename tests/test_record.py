"""`reelforge record`: a post already published by hand, registered locally with its permalink,
date, account and formats, without network, commit, push or Instagram."""

import json
import socket
from pathlib import Path
from unittest import mock

from reelforge import config

from .examples import run_cli
from .test_handoff import HandoffProjectTest

URL = "https://www.instagram.com/p/ABC_123/"
DAY = "2026-12-16"


class RecordTest(HandoffProjectTest):
    def setUp(self) -> None:
        super().setUp()
        self.write_config(formats=("reel", "carousel"))
        # No network at all: any connection fails the test.
        refuse = mock.patch.object(
            socket.socket, "connect", lambda *a: self.fail("record opened a connection")
        )
        refuse.start()
        self.addCleanup(refuse.stop)
        # The content is a git repo: record must still commit and push nothing (subprocess.run
        # fails the test, see HandoffProjectTest).
        (self.root / "content/.git").mkdir()
        self.draft = self.write_explainer("skydive", slide_count=2, formats=["carousel"])
        (self.draft / "logos").mkdir()
        (self.draft / "logos/openai.com.png").write_bytes(b"logo")
        (self.draft / "visual.json").write_text('{"slides": {"2": {"icon": "terminal"}}}')
        self.published = self.root / "content/published/skydive"

    def files(self, folder: Path) -> dict[str, bytes]:
        return {
            str(path.relative_to(folder)): path.read_bytes()
            for path in sorted(folder.rglob("*"))
            if path.is_file()
        }

    def record(self, *args: str) -> tuple[str, object]:
        return run_cli("record", *args)

    def test_record_moves_the_draft_keeping_every_file_and_writes_the_publication(self):
        before = self.files(self.draft)
        printed, code = self.record("skydive", "--url", URL, "--date", DAY, "--account=spat.i00")
        self.assertEqual(code, 0, code)
        self.assertEqual(
            printed,
            f"skydive: recorded in published/ ({URL}, {DAY}, spat.i00, carousel)\n",
        )
        self.assertFalse(self.draft.exists())
        after = self.files(self.published)
        publication = json.loads(after.pop("publication.json"))
        self.assertEqual(after, before)
        self.assertEqual(
            publication,
            {"url": URL, "date": DAY, "account": "spat.i00", "formats": ["carousel"]},
        )
        item = json.loads(run_cli("handoff", "skydive", "--json")[0])
        self.assertEqual(item["state"], "published")
        self.assertEqual(item["publication"], publication)
        summary, _ = run_cli("handoff", "skydive")
        self.assertIn(f"published: {URL} on {DAY} by spat.i00", summary)

    def test_the_account_comes_from_page_account_and_the_url_is_made_canonical(self):
        toml = self.root / "reelforge.toml"
        toml.write_text(toml.read_text().replace("[page]\n", '[page]\naccount = "spat.i00"\n'))
        config.project.cache_clear()
        _, code = self.record(
            "skydive", "--url=https://instagram.com/p/ABC_123?igsh=x", f"--date={DAY}"
        )
        self.assertEqual(code, 0, code)
        publication = json.loads((self.published / "publication.json").read_text())
        self.assertEqual(publication["url"], URL)
        self.assertEqual(publication["account"], "spat.i00")

    def test_repeating_the_same_record_leaves_one_registration(self):
        args = ("skydive", "--url", URL, "--date", DAY, "--account=spat.i00")
        self.assertEqual(self.record(*args)[1], 0)
        saved = (self.published / "publication.json").read_bytes()
        printed, code = self.record(*args)
        self.assertEqual(code, 0, code)
        self.assertEqual(printed, "skydive: already recorded in published/, nothing to do\n")
        self.assertEqual((self.published / "publication.json").read_bytes(), saved)
        self.assertEqual(
            [p.parent.name for p in (self.root / "content").glob("*/skydive")], ["published"]
        )

    def test_a_conflicting_record_keeps_the_original_and_stops_clearly(self):
        self.assertEqual(
            self.record("skydive", "--url", URL, "--date", DAY, "--account=spat.i00")[1], 0
        )
        saved = (self.published / "publication.json").read_bytes()
        printed, code = self.record(
            "skydive",
            "--url",
            "https://www.instagram.com/p/OTHER/",
            "--date",
            DAY,
            "--account=spat.i00",
        )
        self.assertEqual(printed, "")
        self.assertEqual(
            code,
            f"skydive: already recorded as {URL} on {DAY} by spat.i00, not as "
            f"https://www.instagram.com/p/OTHER/ on {DAY} by spat.i00: publication.json is "
            "kept unchanged",
        )
        self.assertEqual((self.published / "publication.json").read_bytes(), saved)

    def test_a_permalink_of_another_post_stops(self):
        self.assertEqual(
            self.record("skydive", "--url", URL, "--date", DAY, "--account=spat.i00")[1], 0
        )
        self.write_explainer("other", slide_count=2)
        _, code = self.record("other", "--url", URL, "--date", DAY, "--account=spat.i00")
        self.assertEqual(code, f"other: {URL} is already recorded for skydive")
        self.assertTrue((self.root / "content/drafts/other").is_dir())

    def test_wrong_data_stops_before_anything_moves(self):
        for args, reason in (
            (("--url", "https://example.com/p/X/", "--date", DAY), "is not the permalink"),
            (("--url", URL, "--date", "16/12/2026"), "is not a date as YYYY-MM-DD"),
            (("--url", URL, "--date", "2026-02-30"), "is not a date as YYYY-MM-DD"),
            (("--url", URL), "needs --url=<permalink> and --date=YYYY-MM-DD"),
            (("--url", URL, "--date", DAY, "--formats=gif"), "unknown formats: gif"),
            (("--url", URL, "--date", DAY, "--account=no spaces"), "is not an Instagram account"),
            (("--url", URL, "--date", DAY, "--bogus"), "record does not know --bogus"),
        ):
            with self.subTest(args=args):
                extra = () if any(a.startswith("--account") for a in args) else ("--account=a",)
                printed, code = self.record("skydive", *args, *extra)
                self.assertEqual(printed, "")
                self.assertIsInstance(code, str)
                self.assertIn(reason, code)
                self.assertTrue(code.startswith("skydive: "), code)
                self.assertTrue((self.draft / "copy.json").is_file())
                self.assertFalse((self.draft / "publication.json").exists())
                self.assertFalse(self.published.exists())

    def test_without_an_account_it_says_where_to_give_one(self):
        _, code = self.record("skydive", "--url", URL, "--date", DAY)
        self.assertEqual(
            code,
            "skydive: no account: give --account=<handle> or set page.account in reelforge.toml",
        )
        self.assertTrue(self.draft.is_dir())

    def test_explicit_formats_and_an_unknown_post(self):
        _, code = self.record(
            "skydive", "--url", URL, "--date", DAY, "--account=a", "--formats=carousel,reel"
        )
        self.assertEqual(code, 0, code)
        publication = json.loads((self.published / "publication.json").read_text())
        self.assertEqual(publication["formats"], ["carousel", "reel"])
        _, missing = self.record("nope", "--url", URL, "--date", DAY, "--account=a")
        self.assertIsInstance(missing, str)
        self.assertTrue(missing.startswith("nope: not in any state of"), missing)

    def test_the_help_shows_an_example(self):
        printed, _ = run_cli("--help")
        self.assertIn("record skydive --url https://www.instagram.com/p/", printed)
