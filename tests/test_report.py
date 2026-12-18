"""Inbound insights.json contract and `reelforge report` CLI (#49)."""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from reelforge import brand, brand_texts, report
from reelforge import cli as engine

from .examples import run_cli, work_in, write_fake_brand

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_BRAND = ROOT / "tests" / "fixture" / "brand"

CONFIG = """\
[folders]
content = "content"
renders = "out"
examples = "examples"
brand = "brand"

[states]
drafts = "drafts"
approved = "approved"
published = "published"

[page]
type = "educational"
language = "en"
formats = ["reel", "carousel"]
"""

EXPECTED_COLUMNS = (
    "post",
    "kind",
    "model",
    "published",
    "weekday",
    "hour",
    "reading",
    "hook",
    "outfit",
    "slides",
    "views",
    "reach",
    "saved",
    "shares",
    "interactions",
    "saved_pct",
    "shares_pct",
    "avg_watch_s",
    "skip_pct",
    "follows",
    "profile_visits",
    "reader_score",
    "reader_below",
)


def make_project(test: unittest.TestCase, *, with_presenter: bool = True) -> Path:
    """Create a temporary isolated project with optional presenter and clear engine caches."""
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    root = Path(tmp.name).resolve()
    (root / "reelforge.toml").write_text(CONFIG)
    pack = root / "brand"
    pack.mkdir()
    if with_presenter:
        toml = (FIXTURE_BRAND / "brand.toml").read_text().replace('"tests/', f'"{ROOT}/tests/')
        (pack / "brand.toml").write_text(toml)
        shutil.copy(FIXTURE_BRAND / "voce.md", pack)
    else:
        fake_pack = write_fake_brand(root)
        (fake_pack / "voce.md").write_text("Clear, direct tone.")
        (fake_pack / "brand.toml").write_text(
            (fake_pack / "brand.toml").read_text()
            + '\n[texts]\nhashtags = ["#lanterna"]\nclosing = "Follow us."\n'
            + 'emoji = true\nvoice = "voce.md"\n'
        )
        (root / "reelforge.toml").write_text(CONFIG.replace('brand = "brand"', 'brand = "marca"'))
    (root / "content" / "published").mkdir(parents=True)
    work_in(test, root)
    brand.current.cache_clear()
    brand_texts.project.cache_clear()
    test.addCleanup(brand.current.cache_clear)
    test.addCleanup(brand_texts.project.cache_clear)
    return root


def write_explainer(
    content: Path,
    post_id: str,
    *,
    state: str = "published",
    hook: str = "How does vesting work? Three facts. 💡",
    outfit: str | None = None,
    with_poses: bool = True,
    insights: dict | None = None,
) -> Path:
    """Create a valid explainer post folder with optional insights.json."""
    folder = content / state / post_id if state else content / post_id
    folder.mkdir(parents=True, exist_ok=True)
    slides = [
        {"tag": "First", "title": "First point", "text": "Short clear explanation."},
        {"tag": "Second", "title": "Second point", "text": "Another short explanation."},
    ]
    if with_poses:
        slides[0]["pose"] = "spiega"
        slides[1]["pose"] = "indica"
    copy: dict = {
        "format": "explainer",
        "name": f"Post {post_id}",
        "hook": hook,
        "emoji": "💡",
        "reel_seconds": 40,
        "caption": f"{hook}\n\nSummary of the topic.",
        "slides": slides,
    }
    if outfit is not None:
        copy["outfit"] = outfit
    (folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
    (folder / "facts.json").write_text(json.dumps({"research": []}, ensure_ascii=False))
    if insights is not None:
        (folder / "insights.json").write_text(json.dumps(insights, ensure_ascii=False))
    return folder


class EmptyReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_project(self)

    def test_empty_project_outputs_header_only_tsv_and_empty_json(self) -> None:
        out, code = run_cli("report")
        self.assertEqual(code, 0)
        self.assertEqual(out, "\t".join(EXPECTED_COLUMNS) + "\n")
        self.assertEqual(report.COLUMNS, EXPECTED_COLUMNS)

        json_out, json_code = run_cli("report", "--json")
        self.assertEqual(json_code, 0)
        self.assertEqual(json.loads(json_out), [])


class ReportTsvAndJoinTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_project(self)
        self.content = self.root / "content"

    def test_latest_reading_tsv_joins_creative_choices_and_skips_empty_readings(self) -> None:
        auxio_insights = {
            "reel": {
                "id": "17900000001",
                "permalink": "https://www.instagram.com/reel/C001/",
                "published": "2026-11-20T18:15:00+01:00",
                "readings": {
                    "2": {
                        "at": "2026-11-22T18:15:00+00:00",
                        "age_days": 2.0,
                        "metrics": {"views": 400, "reach": 300, "saved": 12, "shares": 3},
                    },
                    "7": {
                        "at": "2026-11-27T18:15:00+00:00",
                        "age_days": 7.0,
                        "metrics": {"views": 900, "reach": 700, "saved": 35, "shares": 14},
                    },
                    "28": {
                        "at": "2026-12-18T18:15:00+00:00",
                        "age_days": 28.0,
                        "metrics": {
                            "views": 1500,
                            "reach": 1200,
                            "likes": 80,
                            "comments": 5,
                            "saved": 42,
                            "shares": 18,
                            "total_interactions": 145,
                            "ig_reels_avg_watch_time": 11400,
                            "reels_skip_rate": 38.2,
                            "follows": 9,
                            "profile_visits": 24,
                        },
                    },
                },
            },
            "post": {
                "id": "17900000002",
                "permalink": "https://www.instagram.com/p/C002/",
                "published": "2026-11-21T09:05:00+01:00",
                "readings": {
                    "2": {
                        "at": "2026-11-23T09:05:00+00:00",
                        "age_days": 2.0,
                        "metrics": {"views": 300, "reach": 250, "saved": 10, "shares": 5},
                    },
                    "7": {
                        "at": "2026-11-28T09:05:00+00:00",
                        "age_days": 7.0,
                        "metrics": {
                            "views": 800,
                            "reach": 640,
                            "saved": 32,
                            "shares": 16,
                            "total_interactions": 95,
                            "ig_reels_avg_watch_time": None,
                            "follows": None,
                            "profile_visits": 11,
                        },
                    },
                },
            },
            "pending": {
                "id": "17900000003",
                "readings": {},
            },
        }
        write_explainer(self.content, "post-01", insights=auxio_insights)

        out, code = run_cli("report")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(lines[0], "\t".join(EXPECTED_COLUMNS))
        self.assertEqual(len(lines), 3)

        post_row = lines[1].split("\t")
        reel_row = lines[2].split("\t")
        self.assertEqual(
            post_row,
            [
                "post-01",
                "post",
                "explainer",
                "2026-11-21",
                "Sat",
                "09:05",
                "7",
                "How does vesting work? Three facts.",
                "base",
                "cover-point-point-closing",
                "800",
                "640",
                "32",
                "16",
                "95",
                "5.0",
                "2.5",
                "",
                "",
                "",
                "11",
                "",
                "",
            ],
        )
        self.assertEqual(
            reel_row,
            [
                "post-01",
                "reel",
                "explainer",
                "2026-11-20",
                "Fri",
                "18:15",
                "28",
                "How does vesting work? Three facts.",
                "base",
                "cover-point-point-closing",
                "1500",
                "1200",
                "42",
                "18",
                "145",
                "3.5",
                "1.5",
                "11.4",
                "38.2",
                "9",
                "24",
                "",
                "",
            ],
        )

    def test_the_reader_test_of_the_publication_is_beside_the_metrics(self) -> None:
        insights = {
            "post": {
                "id": "103",
                "published": "2026-12-18T10:00:00+01:00",
                "readings": {"2": {"metrics": {"views": 10, "reach": 8, "saved": 1}}},
            }
        }
        folder = write_explainer(self.content, "astra", insights=insights)
        (folder / "publication.json").write_text(
            json.dumps({"reader_test": {"variant": "05", "score": 8, "below_threshold": True}})
        )
        json_out, code = run_cli("report", "--json")
        self.assertEqual(code, 0)
        [row] = json.loads(json_out)
        self.assertEqual((row["reader_score"], row["reader_below"]), (8, True))
        tsv_out, code = run_cli("report")
        self.assertEqual(tsv_out.splitlines()[1].split("\t")[-2:], ["8", "yes"])
        (folder / "publication.json").write_text("[not an object]")
        json_out, code = run_cli("report", "--json")
        self.assertEqual(code, 0)
        self.assertIsNone(json.loads(json_out)[0]["reader_score"])

    def test_checkpoint_filtering_and_json_output(self) -> None:
        write_explainer(
            self.content,
            "post-01",
            outfit="linen",
            insights={
                "reel": {
                    "id": "101",
                    "published": "2026-11-20T18:15:00+01:00",
                    "readings": {
                        "2": {"metrics": {"views": 400, "reach": 300, "saved": 12, "shares": 6}},
                        "7": {
                            "metrics": {
                                "views": 950,
                                "reach": 750,
                                "saved": 30,
                                "shares": 15,
                                "total_interactions": 110,
                                "ig_reels_avg_watch_time": 10200,
                                "reels_skip_rate": 41.5,
                                "follows": 4,
                                "profile_visits": 13,
                            }
                        },
                    },
                },
            },
        )
        write_explainer(
            self.content,
            "post-02",
            insights={
                "post": {
                    "id": "102",
                    "published": "2026-11-22T10:00:00+01:00",
                    "readings": {
                        "2": {
                            "metrics": {
                                "views": 500,
                                "reach": 400,
                                "saved": 20,
                                "shares": 8,
                                "total_interactions": 65,
                            }
                        },
                    },
                },
            },
        )

        tsv_out, tsv_code = run_cli("report", "7")
        self.assertEqual(tsv_code, 0)
        lines = tsv_out.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(
            lines[1].split("\t"),
            [
                "post-01",
                "reel",
                "explainer",
                "2026-11-20",
                "Fri",
                "18:15",
                "7",
                "How does vesting work? Three facts.",
                "linen",
                "cover-point-point-closing",
                "950",
                "750",
                "30",
                "15",
                "110",
                "4.0",
                "2.0",
                "10.2",
                "41.5",
                "4",
                "13",
                "",
                "",
            ],
        )

        json_out, json_code = run_cli("report", "2", "--json")
        self.assertEqual(json_code, 0)
        data = json.loads(json_out)
        self.assertEqual(
            data,
            [
                {
                    "post": "post-02",
                    "kind": "post",
                    "model": "explainer",
                    "published": "2026-11-22",
                    "weekday": "Sun",
                    "hour": "10:00",
                    "reading": 2,
                    "hook": "How does vesting work? Three facts.",
                    "outfit": "base",
                    "slides": "cover-point-point-closing",
                    "views": 500,
                    "reach": 400,
                    "saved": 20,
                    "shares": 8,
                    "interactions": 65,
                    "saved_pct": 5.0,
                    "shares_pct": 2.0,
                    "avg_watch_s": None,
                    "skip_pct": None,
                    "follows": None,
                    "profile_visits": None,
                    "reader_score": None,
                    "reader_below": None,
                },
                {
                    "post": "post-01",
                    "kind": "reel",
                    "model": "explainer",
                    "published": "2026-11-20",
                    "weekday": "Fri",
                    "hour": "18:15",
                    "reading": 2,
                    "hook": "How does vesting work? Three facts.",
                    "outfit": "linen",
                    "slides": "cover-point-point-closing",
                    "views": 400,
                    "reach": 300,
                    "saved": 12,
                    "shares": 6,
                    "interactions": None,
                    "saved_pct": 4.0,
                    "shares_pct": 2.0,
                    "avg_watch_s": None,
                    "skip_pct": None,
                    "follows": None,
                    "profile_visits": None,
                    "reader_score": None,
                    "reader_below": None,
                },
            ],
        )

    def test_local_time_uses_entry_offset_and_sorts_newest_first_with_tie_break(self) -> None:
        # 2026-11-20T23:30:00-05:00 == 2026-11-21T04:30:00Z (newest instant, earlier local date)
        # 2026-11-21T01:00:00+02:00 == 2026-11-20T23:00:00Z (tied with +09:00 below)
        # 2026-11-21T08:00:00+09:00 == 2026-11-20T23:00:00Z
        # 2026-11-20T22:45:00+01:00 == 2026-11-20T21:45:00Z (oldest)
        posts = [
            (
                "rome",
                {
                    "post": {
                        "published": "2026-11-20T22:45:00+01:00",
                        "readings": {"7": {"metrics": {"views": 10}}},
                    }
                },
            ),
            (
                "tokyo",
                {
                    "post": {
                        "published": "2026-11-21T08:00:00+09:00",
                        "readings": {"7": {"metrics": {"views": 20}}},
                    }
                },
            ),
            (
                "tie-a",
                {
                    "post": {
                        "published": "2026-11-21T01:00:00+02:00",
                        "readings": {"7": {"metrics": {"views": 30}}},
                    }
                },
            ),
            (
                "nyc",
                {
                    "reel": {
                        "published": "2026-11-20T23:30:00-05:00",
                        "readings": {"7": {"metrics": {"views": 40}}},
                    },
                    "post": {
                        "published": "2026-11-20T23:30:00-05:00",
                        "readings": {"7": {"metrics": {"views": 41}}},
                    },
                },
            ),
        ]
        for post_id, insights in posts:
            write_explainer(self.content, post_id, insights=insights)

        out, code = run_cli("report", "--json")
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual(
            [
                (row["post"], row["kind"], row["published"], row["weekday"], row["hour"])
                for row in rows
            ],
            [
                ("nyc", "post", "2026-11-20", "Fri", "23:30"),
                ("nyc", "reel", "2026-11-20", "Fri", "23:30"),
                ("tie-a", "post", "2026-11-21", "Sat", "01:00"),
                ("tokyo", "post", "2026-11-21", "Sat", "08:00"),
                ("rome", "post", "2026-11-20", "Fri", "22:45"),
            ],
        )

    def test_discovers_across_states_and_joins_brand_pack_model(self) -> None:
        # A brand-pack model (`scheda`) post in `approved` alongside an explainer in `published`.
        card = self.content / "approved" / "card-01"
        card.mkdir(parents=True)
        (card / "facts.json").write_text(
            json.dumps(
                {
                    "name": "Officine Lumen",
                    "site": "https://www.lumen.example/",
                    "research": [
                        {"url": "https://www.lumen.example/", "fact": "Lampade con 3 sensori"}
                    ],
                },
                ensure_ascii=False,
            )
        )
        (card / "copy.json").write_text(
            json.dumps(
                {
                    "hook": "Smart lamps? Here is how. 💡",
                    "emoji": "💡",
                    "what": "Officine Lumen builds automated lamps.",
                    "slides": [{"kind": "who"}],
                },
                ensure_ascii=False,
            )
        )
        (card / "insights.json").write_text(
            json.dumps(
                {
                    "post": {
                        "published": "2026-11-24T12:00:00+01:00",
                        "readings": {"2": {"metrics": {"views": 320, "reach": 200}}},
                    }
                }
            )
        )
        write_explainer(
            self.content,
            "expl-01",
            state="published",
            insights={
                "reel": {
                    "published": "2026-11-23T12:00:00+01:00",
                    "readings": {"2": {"metrics": {"views": 500, "reach": 400}}},
                }
            },
        )
        # Sibling copy next to insights.json wins even if the same post id still exists in drafts/.
        write_explainer(
            self.content,
            "expl-01",
            state="drafts",
            hook="Stale draft hook that must not appear.",
        )

        out, code = run_cli("report", "--json")
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual(
            [(r["post"], r["model"], r["slides"], r["hook"]) for r in rows],
            [
                ("card-01", "scheda", "cover-who", "Smart lamps? Here is how."),
                (
                    "expl-01",
                    "explainer",
                    "cover-point-point-closing",
                    "How does vesting work? Three facts.",
                ),
            ],
        )

    def test_joins_meme_and_promo_models(self) -> None:
        meme_dir = self.content / "published" / "meme-01"
        meme_dir.mkdir(parents=True)
        (meme_dir / "pic.png").write_bytes(b"png")
        (meme_dir / "copy.json").write_text(
            json.dumps(
                {
                    "format": "meme",
                    "name": "Meme 01",
                    "setup": "Friday release",
                    "hook": "Why did it work?",
                    "image": "pic.png",
                    "caption": "Caption here.",
                }
            )
        )
        (meme_dir / "insights.json").write_text(
            json.dumps(
                {
                    "post": {
                        "published": "2026-11-26T10:00:00+01:00",
                        "readings": {"2": {"metrics": {"views": 900, "reach": 600, "shares": 60}}},
                    }
                }
            )
        )

        promo_dir = self.content / "published" / "promo-01"
        promo_dir.mkdir(parents=True)
        (promo_dir / "facts.json").write_text(
            json.dumps({"research": [{"url": "https://example.org/p", "fact": "42 teams"}]})
        )
        (promo_dir / "copy.json").write_text(
            json.dumps(
                {
                    "format": "promo",
                    "name": "Promo 01",
                    "hook": "Cut your filing time in half?",
                    "emoji": "⚡",
                    "reel_seconds": 45,
                    "offer": {
                        "tag": "Offer",
                        "title": "Fast setup",
                        "text": "Start in minutes.",
                        "pose": "spiega",
                    },
                    "proof": {
                        "tag": "Proof",
                        "title": "Teams onboard",
                        "value": "42",
                        "label": "teams running in production",
                        "source": "https://example.org/p",
                        "pose": "presenta",
                    },
                    "cta": {
                        "tag": "Next",
                        "title": "Try it now",
                        "text": "Link in bio.",
                        "pose": "indica",
                    },
                    "caption": "Try it today.",
                }
            )
        )
        (promo_dir / "insights.json").write_text(
            json.dumps(
                {
                    "reel": {
                        "published": "2026-11-25T10:00:00+01:00",
                        "readings": {"2": {"metrics": {"views": 500, "profile_visits": 19}}},
                    }
                }
            )
        )

        out, code = run_cli("report", "--json")
        self.assertEqual(code, 0, code)
        rows = json.loads(out)
        self.assertEqual(
            [(r["post"], r["model"], r["slides"], r["profile_visits"]) for r in rows],
            [
                ("meme-01", "meme", "image", None),
                ("promo-01", "promo", "cover-point-point-point-closing", 19),
            ],
        )


class PresenterlessAndFolderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_project(self, with_presenter=False)

    def test_presenterless_brand_zero_reach_zero_rates_and_tsv_hook_sanitization(self) -> None:
        custom = self.root / "external-content"
        write_explainer(
            custom,
            "zero-reach",
            state="",
            hook="Line one\n\tLine\r\ntwo 💡",
            with_poses=False,
            insights={
                "reel": {
                    "published": "2026-11-25T14:00:00Z",
                    "readings": {
                        "2": {
                            "metrics": {
                                "views": 50,
                                "reach": 0,
                                "saved": 5,
                                "shares": 2,
                                "ig_reels_avg_watch_time": 0,
                            }
                        }
                    },
                }
            },
        )
        write_explainer(
            self.root / "examples",
            "zero-saved",
            state="",
            hook="Simple hook",
            with_poses=False,
            insights={
                "post": {
                    "published": "2026-11-24T12:00:00+00:00",
                    "readings": {
                        "2": {
                            "metrics": {
                                "views": 250,
                                "reach": 200,
                                "saved": 0,
                                "shares": 0,
                            }
                        }
                    },
                }
            },
        )

        tsv_out, tsv_code = run_cli("report", f"--content={custom}")
        self.assertEqual(tsv_code, 0)
        fields = tsv_out.splitlines()[1].split("\t")
        self.assertEqual(
            fields,
            [
                "zero-reach",
                "reel",
                "explainer",
                "2026-11-25",
                "Wed",
                "14:00",
                "2",
                "Line one Line two",
                "",
                "cover-point-point",
                "50",
                "0",
                "5",
                "2",
                "",
                "",
                "",
                "0.0",
                "",
                "",
                "",
                "",
                "",
            ],
        )

        json_out, json_code = run_cli("report", "--example", "--json")
        self.assertEqual(json_code, 0)
        [example_row] = json.loads(json_out)
        self.assertIsNone(example_row["outfit"])
        self.assertEqual(example_row["slides"], "cover-point-point")
        self.assertEqual(example_row["saved_pct"], 0.0)
        self.assertEqual(example_row["shares_pct"], 0.0)
        self.assertIsNone(example_row["avg_watch_s"])


class ReportErrorsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = make_project(self)
        self.content = self.root / "content"

    def test_invalid_checkpoint_exits_with_one_line_and_unknown_flag_shows_usage(self) -> None:
        for bad in ("0", "-1", "abc", "²"):
            with self.subTest(checkpoint=bad):
                out, code = run_cli("report", bad)
                self.assertEqual(out, "")
                self.assertEqual(
                    code,
                    f"«{bad}» is not a checkpoint: pass a positive integer day, such as 2, 7 or 28",
                )
        out, code = run_cli("report", "--bogus")
        self.assertEqual(out, "")
        self.assertEqual(code, engine.USAGE)

    def test_malformed_insights_stops_with_one_line_naming_file_and_reason(self) -> None:
        cases = [
            ("not-json", "{bad json"),
            ("non-object-root", json.dumps([])),
            ("entry-not-dict", json.dumps({"reel": "bad"})),
            ("missing-readings", json.dumps({"reel": {"id": "1"}})),
            ("readings-not-dict", json.dumps({"reel": {"readings": []}})),
            ("zero-day", json.dumps({"reel": {"readings": {"0": {"metrics": {}}}}})),
            ("negative-day", json.dumps({"reel": {"readings": {"-2": {"metrics": {}}}}})),
            ("alpha-day", json.dumps({"reel": {"readings": {"seven": {"metrics": {}}}}})),
            ("unicode-digit-day", json.dumps({"reel": {"readings": {"²": {"metrics": {}}}}})),
            (
                "missing-published",
                json.dumps({"reel": {"readings": {"7": {"metrics": {}}}}}),
            ),
            (
                "invalid-published",
                json.dumps(
                    {"reel": {"published": "not-a-date", "readings": {"7": {"metrics": {}}}}}
                ),
            ),
            (
                "reading-not-dict",
                json.dumps(
                    {"reel": {"published": "2026-11-20T10:00:00+00:00", "readings": {"7": "bad"}}}
                ),
            ),
            (
                "missing-metrics",
                json.dumps(
                    {"reel": {"published": "2026-11-20T10:00:00+00:00", "readings": {"7": {}}}}
                ),
            ),
            (
                "date-only-published",
                json.dumps(
                    {"reel": {"published": "2026-11-20", "readings": {"7": {"metrics": {}}}}}
                ),
            ),
            (
                "naive-published",
                json.dumps(
                    {
                        "reel": {
                            "published": "2026-11-20T10:00:00",
                            "readings": {"7": {"metrics": {}}},
                        }
                    }
                ),
            ),
            (
                "non-numeric-metric",
                json.dumps(
                    {
                        "reel": {
                            "published": "2026-11-20T10:00:00+00:00",
                            "readings": {"7": {"metrics": {"reach": 100, "saved": "bad"}}},
                        }
                    }
                ),
            ),
            (
                "bool-metric",
                json.dumps(
                    {
                        "reel": {
                            "published": "2026-11-20T10:00:00+00:00",
                            "readings": {"7": {"metrics": {"views": True}}},
                        }
                    }
                ),
            ),
        ]
        for label, payload in cases:
            with self.subTest(case=label):
                tmp_content = self.root / f"bad-{label}"
                folder = tmp_content / "published" / "p1"
                folder.mkdir(parents=True)
                insights_file = folder / "insights.json"
                insights_file.write_text(payload)
                out, code = run_cli("report", f"--content={tmp_content}")
                self.assertEqual(out, "")
                self.assertIsInstance(code, str)
                self.assertNotIn("\n", code)
                self.assertIn(str(insights_file), code)

        # Malformed non-selected reading must still fail when filtering by checkpoint.
        filtered_bad = self.root / "bad-unselected" / "published" / "p1"
        filtered_bad.mkdir(parents=True)
        bad_file = filtered_bad / "insights.json"
        bad_file.write_text(
            json.dumps(
                {
                    "reel": {
                        "published": "2026-11-20T10:00:00+00:00",
                        "readings": {"2": "corrupt", "7": {"metrics": {"views": 10}}},
                    }
                }
            )
        )
        f_out, f_code = run_cli("report", "7", f"--content={self.root / 'bad-unselected'}")
        self.assertEqual(f_out, "")
        self.assertIsInstance(f_code, str)
        self.assertNotIn("\n", f_code)
        self.assertIn(str(bad_file), f_code)

    def test_non_string_hook_stops_with_one_line_naming_insights_file(self) -> None:
        folder = self.content / "published" / "film"
        folder.mkdir(parents=True)
        insights_file = folder / "insights.json"
        insights_file.write_text(
            json.dumps(
                {
                    "reel": {
                        "published": "2026-11-20T10:00:00+00:00",
                        "hook": 42,
                        "readings": {"2": {"metrics": {}}},
                    }
                }
            )
        )
        out, code = run_cli("report")
        self.assertEqual(out, "")
        self.assertIsInstance(code, str)
        self.assertNotIn("\n", code)
        self.assertIn(str(insights_file), code)
        self.assertIn("hook", code)


class PostWithoutCopyTest(unittest.TestCase):
    """A post made outside the Engine (a film with no copy.json) still has real numbers: it is
    reported with the hook the publishing app saved in insights.json, and no creative choices."""

    def setUp(self) -> None:
        self.root = make_project(self)
        self.content = self.root / "content"

    def test_a_post_without_copy_json_is_reported_with_the_insights_hook_and_a_warning(
        self,
    ) -> None:
        folder = self.content / "published" / "film"
        folder.mkdir(parents=True)
        (folder / "insights.json").write_text(
            json.dumps(
                {
                    "reel": {
                        "published": "2026-11-20T11:45:00+01:00",
                        "hook": "Looking for a job in Turin? 🤖 They hire.",
                        "readings": {"7": {"metrics": {"views": 80, "reach": 40, "saved": 2}}},
                    }
                },
                ensure_ascii=False,
            )
        )
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            out, code = run_cli("report", "7", "--json")
        self.assertEqual(code, 0)
        [row] = json.loads(out)
        self.assertEqual(row["post"], "film")
        self.assertEqual(row["kind"], "reel")
        # The hook without its emoji, as for a composed post.
        self.assertEqual(row["hook"], "Looking for a job in Turin? They hire.")
        self.assertEqual((row["model"], row["outfit"], row["slides"]), ("", "", ""))
        self.assertEqual((row["published"], row["hour"]), ("2026-11-20", "11:45"))
        self.assertEqual((row["views"], row["saved_pct"]), (80, 5.0))
        [warning] = errors.getvalue().splitlines()
        self.assertIn("film", warning)
        self.assertIn("copy.json", warning)

    def test_without_a_hook_the_post_is_still_reported_with_an_empty_hook(self) -> None:
        folder = self.content / "published" / "film"
        folder.mkdir(parents=True)
        (folder / "insights.json").write_text(
            json.dumps(
                {
                    "reel": {
                        "published": "2026-11-20T11:45:00+01:00",
                        "readings": {"2": {"metrics": {"reach": 10}}},
                    }
                }
            )
        )
        with contextlib.redirect_stderr(io.StringIO()):
            out, code = run_cli("report", "--json")
        self.assertEqual(code, 0)
        [row] = json.loads(out)
        self.assertEqual((row["post"], row["hook"], row["reach"]), ("film", "", 10))

    def test_a_composed_post_keeps_the_hook_of_its_copy_json(self) -> None:
        insights = {
            "reel": {
                "published": "2026-11-20T18:30:00+01:00",
                "hook": "Another hook from the caption",
                "readings": {"7": {"metrics": {"reach": 50}}},
            }
        }
        write_explainer(self.content, "card", insights=insights)
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            out, code = run_cli("report", "--json")
        self.assertEqual(code, 0)
        [row] = json.loads(out)
        self.assertEqual(row["hook"], "How does vesting work? Three facts.")
        self.assertEqual(row["model"], "explainer")
        self.assertEqual(errors.getvalue(), "")


class OutdatedTextsTest(unittest.TestCase):
    """A published post keeps the texts that went out, even after the brand pack's rules change:
    its numbers still count."""

    def setUp(self) -> None:
        self.root = make_project(self)
        self.content = self.root / "content"

    def test_a_published_post_failing_todays_text_rules_is_still_reported_with_a_warning(
        self,
    ) -> None:
        insights = {
            "reel": {
                "published": "2026-11-20T18:30:00+01:00",
                "readings": {"7": {"metrics": {"views": 100, "reach": 50, "saved": 5}}},
            }
        }
        folder = write_explainer(self.content, "old-post", insights=insights)
        copy = json.loads((folder / "copy.json").read_text())
        # A phrase the brand pack now avoids (texts.avoid of the fixture brand).
        copy["caption"] += "\n\nFrase da non dire."
        (folder / "copy.json").write_text(json.dumps(copy, ensure_ascii=False))
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            out, code = run_cli("report", "--json")
        self.assertEqual(code, 0)
        [row] = json.loads(out)
        self.assertEqual(row["post"], "old-post")
        self.assertEqual(row["model"], "explainer")
        # The hook as composed, without its emoji.
        self.assertEqual(row["hook"], "How does vesting work? Three facts.")
        # The same creative choices a passing post would report.
        self.assertEqual(row["slides"], "cover-point-point-closing")
        self.assertEqual((row["views"], row["saved_pct"]), (100, 10.0))
        [warning] = errors.getvalue().splitlines()
        self.assertIn("old-post", warning)
        self.assertIn("frase da non dire", warning.lower())
