"""The reader test of a carousel (reelforge variants …), with simulated reader answers: no model
is ever called. The page has two profiles: `dev`, five criteria from 0 to 2 in steps of 0.5 and a
threshold strictly above 8, and `junior`, two criteria with its own threshold."""

import io
import json
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from reelforge import config

from .examples import run_cli
from .test_handoff import HandoffProjectTest

DEV = ("clear", "useful", "new", "concrete", "worth saving")
JUNIOR = ("clear", "doable")
NAMES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
READER_TEST = """
[reader_test]
variants = 10
criteria = ["clear", "useful", "new", "concrete", "worth saving"]
scale = { min = 0, max = 2, step = 0.5 }
threshold = 8
profiles.dev = { file = "readers/dev.md" }
profiles.junior = { file = "readers/junior.md", criteria = ["clear", "doable"], \
scale = { min = 0, max = 2, step = 1 }, threshold = 2 }
"""


def scores_for(total: float, criteria: tuple[str, ...] = DEV, step: float = 0.5) -> dict:
    """A grid whose sum is `total`, filled from the first criterion."""
    scores, left = {}, total
    for criterion in criteria:
        given = min(2, left)
        scores[criterion] = given
        left -= given
    assert left == 0 and all((value / step).is_integer() for value in scores.values())
    return scores


def answer(total: float, criteria: tuple[str, ...] = DEV, **overrides: object) -> str:
    data = {
        "story": "It says to save every month.",
        "scores": scores_for(total, criteria, 1 if criteria == JUNIOR else 0.5),
        "doubt": "Which bank?",
        "doubt_slide": 2,
        **overrides,
    }
    return json.dumps(data)


class ReaderProject(HandoffProjectTest):
    """The project of the reader test, with the helpers of its tests."""

    def setUp(self) -> None:
        super().setUp()
        (self.root / "reelforge.toml").write_text(
            (self.root / "reelforge.toml").read_text() + READER_TEST
        )
        config.project.cache_clear()
        readers = self.root / "readers"
        readers.mkdir()
        (readers / "dev.md").write_text("A senior developer who reads on the train.")
        (readers / "junior.md").write_text("A junior developer in the first job.")
        self.write_explainer("post", 3)
        self.only_dev()

    def only_dev(self, **brief: object) -> None:
        """A brief that picks the dev profile alone (and `brief` on top)."""
        values = {"profiles": ["dev"], **brief}
        lines = [f"{key} = {json.dumps(value)}" for key, value in values.items()]
        (self.root / "out" / "post").mkdir(parents=True, exist_ok=True)
        (self.root / "out" / "post" / "brief.md").write_text(
            '+++\nid = "post"\n[reader_test]\n' + "\n".join(lines) + "\n+++\n# Brief\n"
        )

    def variant(self, number: int, hook: str | None = None, **overrides: object) -> Path:
        copy = json.loads((self.root / "content/drafts/post/copy.json").read_text())
        copy["hook"] = hook or f"Variant {NAMES[number - 1]} hook?"
        copy["slides"][0]["title"] = f"Angle {NAMES[number - 1]}"
        copy.update(overrides)
        folder = self.root / "out" / "post" / "variants" / f"{number:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "copy.json").write_text(json.dumps(copy))
        return folder

    def check_json(self) -> dict:
        printed, code = run_cli("variants", "check", "post", "--json")
        self.assertEqual(code, 0, printed)
        return json.loads(printed)

    def record(self, variant: str, profile: str, text: str) -> tuple[str, object]:
        file = self.root / "answer.json"
        file.write_text(text)
        return run_cli("variants", "record", "post", variant, profile, str(file))

    def read_all(self, totals: dict[int, float], profile: str = "dev") -> None:
        for number, total in totals.items():
            criteria = JUNIOR if profile == "junior" else DEV
            printed, code = self.record(f"{number:02d}", profile, answer(total, criteria))
            self.assertEqual(code, 0, printed)


class ReaderTestTest(ReaderProject):
    def test_ten_variants_ten_isolated_requests_and_no_render(self) -> None:
        for number in range(1, 11):
            self.variant(number)
        state = self.check_json()
        self.assertEqual(len(state["to_read"]), 10)
        prompts = [Path(item["prompt"]).read_text() for item in state["to_read"]]
        self.assertEqual(len(set(prompts)), 10)
        for number, text in enumerate(prompts, start=1):
            self.assertIn(f"Variant {NAMES[number - 1]} hook?", text)
            others = [n for n in range(1, 11) if n != number]
            self.assertFalse(any(f"Variant {NAMES[n - 1]} hook?" in text for n in others))
            self.assertIn("A senior developer who reads on the train.", text)
        self.assertFalse((self.root / "out" / "post" / "carousel").exists())
        self.assertEqual(state["settings"]["profiles"][0]["threshold"], 8)

    def test_the_effective_settings_come_before_the_agents(self) -> None:
        self.variant(1)
        printed, code = run_cli("variants", "check", "post")
        self.assertEqual(code, 0, printed)
        self.assertIn("variants 10, language en", printed)
        self.assertIn(
            "profile dev: clear, useful, new, concrete, worth saving; 0 to 2 in steps of 0.5; "
            "sum > 8 (dev.md)",
            printed,
        )
        self.assertIn("1 variants written of the 10 asked", printed)

    def test_the_reader_sees_the_visible_text_only(self) -> None:
        folder = self.variant(1, caption="Saving monthly. CAPTION-ONLY detail\n\nMore.")
        copy = json.loads((folder / "copy.json").read_text())
        copy["slides"][1]["bubble"] = "Wait, 3% a year?"
        copy["slides"][1]["layout"] = "split"
        (folder / "copy.json").write_text(json.dumps(copy))
        brand = (self.brand_dir / "brand.toml").read_text()
        (self.brand_dir / "brand.toml").write_text(brand + "\n[layouts.point]\nsplit = {}\n")
        from reelforge import brand as brand_module

        brand_module.current.cache_clear()
        state = self.check_json()
        self.assertEqual(state["to_read"][0]["variant"], "01", state)
        reader = json.loads((folder / "reader.json").read_text())
        text = json.dumps(reader)
        self.assertNotIn("CAPTION-ONLY", text)
        self.assertNotIn("split", text)
        self.assertNotIn("pose", text)
        self.assertEqual(reader["slides"][1]["bubble"], "Wait, 3% a year?")
        self.assertEqual(reader["hook"], "Variant one hook?")
        self.assertEqual(len(reader["slides"]), 3)
        request = (folder / "dev.md").read_text()
        self.assertNotIn("CAPTION-ONLY", request)
        self.assertNotIn("threshold", request)
        self.assertNotIn("> 8", request)

    def test_broken_variants_and_exact_duplicates_are_not_read(self) -> None:
        self.variant(1)
        self.variant(2, slides=[])
        duplicate = self.root / "out/post/variants/03"
        duplicate.mkdir()
        (duplicate / "copy.json").write_text((self.variant(1) / "copy.json").read_text())
        state = self.check_json()
        self.assertEqual([item["variant"] for item in state["to_read"]], ["01"])
        by_id = {item["id"]: item for item in state["variants"]}
        self.assertFalse(by_id["02"]["usable"])
        self.assertTrue(by_id["02"]["problems"])
        self.assertEqual(by_id["03"]["duplicate_of"], "01")
        self.assertFalse((self.root / "out/post/variants/02/reader.json").exists())

    def test_only_the_scores_above_the_threshold_are_finalists_and_in_the_zip(self) -> None:
        for number in (1, 2, 3):
            self.variant(number)
        self.read_all({1: 8, 2: 8.5, 3: 9})
        printed, code = run_cli("variants", "rank", "post", "--json")
        self.assertEqual(code, 0, printed)
        ranked = json.loads(printed)
        self.assertEqual(
            [(f["id"], f["score"]) for f in ranked["finalists"]], [("03", 9), ("02", 8.5)]
        )
        self.assertEqual(ranked["finalists"][0]["readings"]["dev"]["doubt"], "Which bank?")
        self.assertIn("not feedback from real people", ranked["simulated"])
        with zipfile.ZipFile(ranked["zip"]) as zipped:
            names = zipped.namelist()
        self.assertEqual(
            sorted(names),
            ["02/copy.json", "02/reading-dev.json", "03/copy.json", "03/reading-dev.json"],
        )
        printed, code = run_cli("variants", "rank", "post")
        self.assertIn("03  9  (dev 9)  «Variant three hook?»", printed)
        self.assertIn("dev understood: It says to save every month.", printed)
        self.assertIn("dev doubt (slide 2): Which bank?", printed)

    def test_no_finalist_stops_before_the_render_with_the_recurring_problems(self) -> None:
        for number in (1, 2):
            self.variant(number)
        self.read_all({1: 8, 2: 6})
        printed, code = run_cli("variants", "rank", "post")
        self.assertEqual(code, 1)
        self.assertIn("no variant above the threshold of every profile, of 2 read", printed)
        self.assertIn("the threshold stays", printed)
        self.assertIn("dev, slide 2, 2 doubts:", printed)
        self.assertIn("worth saving 0", printed)
        self.assertFalse((self.root / "out/post/variants/finalists.zip").exists())

    def test_one_finalist_is_never_picked_and_ties_keep_the_id_order(self) -> None:
        for number in (1, 2, 3):
            self.variant(number)
        self.read_all({1: 9, 2: 6, 3: 9})
        drafts = (self.root / "content/drafts/post/copy.json").read_text()
        printed, code = run_cli("variants", "rank", "post", "--json")
        self.assertEqual([f["id"] for f in json.loads(printed)["finalists"]], ["01", "03"])
        self.assertFalse((self.root / "out/post/variants/choice.json").exists())
        self.assertEqual((self.root / "content/drafts/post/copy.json").read_text(), drafts)

    def test_a_failed_reading_leaves_the_others_and_only_it_is_read_again(self) -> None:
        for number in range(1, 11):
            self.variant(number)
        self.read_all({n: 9 for n in range(1, 10)})
        printed, code = self.record("10", "dev", answer(9, doubt_slide=9))
        self.assertNotEqual(code, 0)
        self.assertIn("doubt_slide", str(code))
        out_of_scale = json.dumps(
            {
                "story": "x",
                "scores": dict(scores_for(9), clear=2.25),
                "doubt": "y",
                "doubt_slide": 1,
            }
        )
        printed, code = self.record("10", "dev", out_of_scale)
        self.assertIn("outside 0 to 2 in steps of 0.5", str(code))
        missing = dict(scores_for(9))
        del missing["new"]
        printed, code = self.record("10", "dev", answer(9, scores=missing))
        self.assertIn("the score of «new» is missing", str(code))
        printed, code = run_cli("variants", "rank", "post")
        self.assertIn("incomplete, readings missing: 10 by dev", str(code))
        state = self.check_json()
        self.assertEqual([(i["variant"], i["profile"]) for i in state["to_read"]], [("10", "dev")])
        printed, code = self.record("10", "dev", "```json\n" + answer(9) + "\n```")
        self.assertEqual(code, 0, printed)
        printed, code = run_cli("variants", "rank", "post")
        self.assertEqual(code, 0, printed)

    def test_the_pick_waits_for_the_author_and_an_image_change_needs_no_new_reading(self) -> None:
        drafts = self.root / "content/drafts/post"
        for name in ("a.png", "b.png"):
            (drafts / name).write_bytes(b"\x89PNG\r\n\x1a\n")
        for number in range(1, 5):
            folder = self.variant(number)
            copy = json.loads((folder / "copy.json").read_text())
            copy["slides"][2] = {"kind": "image", "image": "a.png", "title": "Look", "tag": "See"}
            (folder / "copy.json").write_text(json.dumps(copy))
        self.read_all({1: 9, 2: 9, 3: 9, 4: 9.5})
        printed, code = run_cli("variants", "pick", "post", "la 04")
        self.assertEqual(code, 0, printed)
        picked = json.loads((drafts / "copy.json").read_text())
        self.assertEqual(picked["hook"], "Variant four hook?")
        self.assertTrue((self.root / "out/post/variants/replaced/01.json").is_file())
        printed, code = run_cli("check", "post")
        self.assertEqual(code, 0, printed)
        picked["slides"][2]["image"] = "b.png"
        (drafts / "copy.json").write_text(json.dumps(picked))
        printed, code = run_cli("check", "post")
        self.assertEqual(code, 0, printed)
        picked["hook"] = "A longer hook that explains more?"
        (drafts / "copy.json").write_text(json.dumps(picked))
        printed, code = run_cli("check", "post")
        self.assertIn("is not the variant 04 the readers read", str(code))
        self.assertIn('+  "hook": "A longer hook that explains more?"', str(code))
        printed, code = run_cli("render", "post")
        self.assertIn("is not the variant 04 the readers read", str(code))

    def test_a_variant_changed_after_the_reading_is_read_again_alone(self) -> None:
        for number in (1, 2):
            self.variant(number)
        self.read_all({1: 9, 2: 9})
        self.variant(2, hook="A new angle?")
        state = self.check_json()
        self.assertEqual([(i["variant"], i["profile"]) for i in state["to_read"]], [("02", "dev")])
        readings = sorted((self.root / "out/post/variants/readings").glob("02.dev.*.json"))
        self.assertEqual(len(readings), 1)
        self.assertEqual(json.loads(readings[0].read_text())["read"]["hook"], "Variant two hook?")

    def test_a_changed_profile_makes_the_old_scores_not_comparable(self) -> None:
        self.variant(1)
        self.read_all({1: 9})
        (self.root / "readers/dev.md").write_text("A senior developer who hates jargon.")
        state = self.check_json()
        self.assertEqual([(i["variant"], i["profile"]) for i in state["to_read"]], [("01", "dev")])

    def test_two_profiles_a_finalist_passes_both_and_ranks_by_the_lowest(self) -> None:
        (self.root / "out/post/brief.md").unlink()
        for number in (1, 2, 3):
            self.variant(number)
        self.read_all({1: 10, 2: 9, 3: 10})
        self.read_all({1: 3, 2: 4, 3: 2}, "junior")
        printed, code = run_cli("variants", "rank", "post", "--json")
        finalists = json.loads(printed)["finalists"]
        self.assertEqual([f["id"] for f in finalists], ["02", "01"])
        self.assertEqual(finalists[0]["scores"], {"dev": 9, "junior": 4})
        self.assertEqual(finalists[0]["score"], 0.9)
        self.assertEqual(finalists[1]["score"], 0.75)
        printed, code = run_cli("variants", "rank", "post")
        self.assertIn("02  lowest 90%  (dev 9, junior 4)", printed)

    def test_the_brief_picks_the_second_profile_with_its_own_grid(self) -> None:
        self.only_dev(profiles=["junior"], variants=3)
        for number in (1, 2, 3):
            self.variant(number)
        state = self.check_json()
        self.assertEqual(state["settings"]["variants"], 3)
        self.assertEqual(
            [(p["name"], p["criteria"], p["threshold"]) for p in state["settings"]["profiles"]],
            [("junior", ["clear", "doable"], 2)],
        )
        self.read_all({1: 4, 2: 3, 3: 2}, "junior")
        printed, code = run_cli("variants", "rank", "post", "--json")
        self.assertEqual([f["id"] for f in json.loads(printed)["finalists"]], ["01", "02"])

    def test_the_brief_cannot_name_an_unknown_profile(self) -> None:
        self.only_dev(profiles=["nobody"])
        printed, code = run_cli("variants", "check", "post")
        self.assertIn("the profile «nobody» is not in [reader_test.profiles]", str(code))

    def test_the_pick_never_touches_an_approved_post(self) -> None:
        self.variant(1)
        self.read_all({1: 9})
        approved = self.root / "content/approved/post"
        (self.root / "content/drafts/post").rename(approved)
        before = (approved / "copy.json").read_text()
        printed, code = run_cli("variants", "pick", "post", "01")
        self.assertIn("post is already approved", str(code))
        self.assertEqual((approved / "copy.json").read_text(), before)

    def test_pick_prune_removes_the_discarded_variants_and_the_archives_only(self) -> None:
        self.write_explainer("other", 3)
        other = self.root / "out/other/variants/01"
        other.mkdir(parents=True)
        (other / "copy.json").write_text("{}")
        for number in (1, 2, 3):
            self.variant(number)
        self.read_all({1: 9, 2: 9.5, 3: 6})
        printed, code = run_cli("variants", "pick", "post", "02", "--prune")
        self.assertEqual(code, 0, printed)
        variants = self.root / "out/post/variants"
        self.assertEqual(
            sorted(p.name for p in variants.iterdir() if p.is_dir()), ["02", "readings", "replaced"]
        )
        self.assertEqual([p.name.split(".")[0] for p in (variants / "readings").iterdir()], ["02"])
        self.assertFalse((variants / "finalists.zip").exists())
        self.assertFalse((variants / "ranking.json").exists())
        self.assertTrue((other / "copy.json").is_file())

    def test_a_project_without_the_option_keeps_its_flow(self) -> None:
        self.write_config()
        printed, code = run_cli("variants", "check", "post")
        self.assertIn("the project has no reader test", str(code))
        printed, code = run_cli("check", "post")
        self.assertEqual(code, 0, printed)

    def test_the_settings_are_checked_when_the_project_loads(self) -> None:
        toml = self.root / "reelforge.toml"
        cases = {
            "threshold = 8\n": ('threshold = "high"\n', "reader_test.threshold is a number"),
            "variants = 10\n": ("variants = 0\n", "reader_test.variants is a whole number"),
            "step = 0.5 }": ("step = 0.3 }", "the steps go from min to max exactly"),
        }
        original = toml.read_text()
        for old, (new, message) in cases.items():
            with self.subTest(message):
                toml.write_text(original.replace(old, new, 1))
                config.project.cache_clear()
                printed, code = run_cli("variants", "check", "post")
                self.assertIn(message, str(code))
        toml.write_text(original + "\n[reader_test.extra]\n")
        config.project.cache_clear()
        printed, code = run_cli("info")
        self.assertIn("reader_test.extra is not a key of reader_test", str(code))

    def test_record_reads_the_answer_from_stdin(self) -> None:
        self.variant(1)
        with mock.patch("sys.stdin", io.StringIO(answer(9))), redirect_stdout(io.StringIO()):
            printed, code = run_cli("variants", "record", "post", "01", "dev", "-")
        self.assertEqual(code, 0, printed)


class SeveralReadingsTest(ReaderProject):
    """`readings` and `aggregate`: several fresh readers of the same text, one combined score,
    and the opinions that never count."""

    def record_opinion(self, variant: str, text: str) -> tuple[str, object]:
        file = self.root / "answer.json"
        file.write_text(text)
        return run_cli("variants", "record", "post", variant, "dev", str(file), "--opinion")

    def test_two_readings_are_asked_and_their_mean_ranks(self) -> None:
        self.only_dev(readings=2, aggregate="mean")
        self.variant(5)
        self.read_all({5: 8})
        state = self.check_json()
        self.assertEqual(
            [(i["variant"], i["profile"], i["missing"]) for i in state["to_read"]],
            [("05", "dev", 1)],
        )
        self.assertEqual(state["settings"]["profiles"][0]["readings"], 2)
        printed, code = run_cli("variants", "check", "post")
        self.assertIn("variant 05: to read by dev (1 of 2 readings missing)", printed)
        printed, code = run_cli("variants", "rank", "post")
        self.assertIn("incomplete, readings missing: 05 by dev", str(code))
        self.read_all({5: 8.5})
        files = sorted(p.name for p in (self.root / "out/post/variants/readings").iterdir())
        self.assertEqual(len(files), 2)
        self.assertTrue(files[1].endswith(".r2.json") or files[0].endswith(".r2.json"))
        printed, code = run_cli("variants", "rank", "post", "--json")
        self.assertEqual(code, 0, printed)
        ranked = json.loads(printed)
        self.assertEqual([f["id"] for f in ranked["finalists"]], ["05"])
        self.assertEqual(ranked["finalists"][0]["score"], 8.25)
        self.assertEqual(
            [r["score"] for r in ranked["finalists"][0]["every_reading"]["dev"]], [8, 8.5]
        )
        self.assertEqual(ranked["finalists"][0]["readings"]["dev"]["scores"], scores_for(8))

    def test_each_aggregate_gives_its_score(self) -> None:
        expected = {"first": 9, "mean": 8.5, "median": 9, "min": 7.5}
        for aggregate, score in expected.items():
            with self.subTest(aggregate):
                readings = self.root / "out/post/variants/readings"
                for file in readings.glob("*.json") if readings.is_dir() else ():
                    file.unlink()
                self.only_dev(readings=3, aggregate=aggregate, threshold=5)
                self.variant(1)
                self.read_all({1: 9})
                self.read_all({1: 7.5})
                self.read_all({1: 9})
                printed, code = run_cli("variants", "rank", "post", "--json")
                self.assertEqual(code, 0, printed)
                self.assertEqual(json.loads(printed)["finalists"][0]["score"], score)

    def test_a_complete_reading_is_never_replaced_and_an_opinion_never_counts(self) -> None:
        self.variant(5)
        self.read_all({5: 8})
        before = sorted((self.root / "out/post/variants/readings").iterdir())
        printed, code = self.record("05", "dev", answer(8.5))
        self.assertIn("variant 05 already has the 1 reading dev asks", str(code))
        self.assertIn("--opinion", str(code))
        self.assertEqual(sorted((self.root / "out/post/variants/readings").iterdir()), before)
        printed, code = self.record_opinion("05", answer(8.5, story="A second reader."))
        self.assertEqual(code, 0, printed)
        self.assertTrue(printed.strip().endswith(".o1.json"))
        printed, code = run_cli("variants", "rank", "post", "--json")
        ranked = json.loads(printed)
        self.assertEqual(ranked["finalists"], [])
        printed, code = run_cli("variants", "rank", "post")
        self.assertIn("no variant above the threshold", printed)
        self.assertIn("05 dev opinion, not counted: 8.5", printed)
        self.assertIn("A second reader.", printed)

    def test_the_opinions_are_in_the_json_of_a_finalist(self) -> None:
        self.variant(1)
        self.read_all({1: 9})
        self.record_opinion("01", answer(5))
        printed, code = run_cli("variants", "rank", "post", "--json")
        finalist = json.loads(printed)["finalists"][0]
        self.assertEqual(finalist["score"], 9)
        self.assertEqual([o["score"] for o in finalist["opinions"]["dev"]], [5])

    def test_the_new_settings_are_checked(self) -> None:
        toml = self.root / "reelforge.toml"
        original = toml.read_text()
        cases = {
            "readings = 0\n": "reader_test.readings is a whole number from 1",
            'aggregate = "max"\n': "reader_test.aggregate is first, mean, median, min",
        }
        for line, message in cases.items():
            with self.subTest(message):
                toml.write_text(original.replace("threshold = 8\n", "threshold = 8\n" + line, 1))
                config.project.cache_clear()
                printed, code = run_cli("variants", "check", "post")
                self.assertIn(message, str(code))


class ExplicitChoiceTest(ReaderProject):
    """`pick --below`: the author's choice under the threshold, with its decision, the history
    of the choices, the revision of the text read and `unpick`."""

    REASON = "The author prefers the new cover"

    def choice(self) -> dict:
        return json.loads((self.root / "out/post/variants/choice.json").read_text())

    def test_a_variant_at_the_threshold_is_picked_only_with_a_reason(self) -> None:
        self.variant(5)
        self.variant(6)
        self.read_all({5: 8, 6: 7})
        printed, code = run_cli("variants", "pick", "post", "05")
        self.assertIn("variant 05 is not a finalist: the finalists are none", str(code))
        self.assertIn('reelforge variants pick post 05 --below "<reason>"', str(code))
        self.assertFalse((self.root / "out/post/variants/choice.json").exists())
        printed, code = run_cli("variants", "pick", "post", "05", "--below", " ")
        self.assertIn("--below needs the reason", str(code))
        printed, code = run_cli(
            "variants", "pick", "post", "05", "--below", self.REASON, "--by", "spati"
        )
        self.assertEqual(code, 0, printed)
        self.assertIn("below the threshold", printed)
        picked = json.loads((self.root / "content/drafts/post/copy.json").read_text())
        self.assertEqual(picked["hook"], "Variant five hook?")
        choice = self.choice()
        self.assertEqual(choice["version"], 2)
        self.assertEqual(choice["variant"], "05")
        self.assertEqual(len(choice["revision"]), 16)
        decision = choice["decision"]
        self.assertEqual(decision["by"], "spati")
        self.assertTrue(decision["below_threshold"])
        self.assertEqual(decision["reason"], self.REASON)
        self.assertEqual(decision["score"], 8)
        self.assertEqual(decision["scores"], {"dev": 8})
        self.assertEqual(decision["thresholds"], {"dev": 8})
        self.assertEqual(decision["finalists"], [])
        self.assertRegex(decision["at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        printed, code = run_cli("check", "post")
        self.assertEqual(code, 0, printed)

    def test_a_finalist_is_never_picked_below_and_a_choice_needs_every_reading(self) -> None:
        self.variant(1)
        self.variant(2)
        self.read_all({1: 9})
        printed, code = run_cli("variants", "pick", "post", "02", "--below", self.REASON)
        self.assertIn("incomplete, readings missing: 02 by dev", str(code))
        self.read_all({2: 5})
        printed, code = run_cli("variants", "pick", "post", "01", "--below", self.REASON)
        self.assertIn("variant 01 is a finalist: pick it without --below", str(code))
        printed, code = run_cli("variants", "pick", "post", "01")
        self.assertEqual(code, 0, printed)
        decision = self.choice()["decision"]
        self.assertFalse(decision["below_threshold"])
        self.assertIsNone(decision["reason"])
        self.assertEqual(decision["finalists"], ["01"])

    def test_a_new_pick_keeps_the_previous_choice_in_the_history(self) -> None:
        self.variant(1)
        self.variant(5)
        self.read_all({1: 9, 5: 8})
        run_cli("variants", "pick", "post", "01")
        printed, code = run_cli("variants", "pick", "post", "05", "--below", self.REASON)
        self.assertEqual(code, 0, printed)
        history = self.root / "out/post/variants/choices"
        self.assertEqual([p.name for p in history.iterdir()], ["01.json"])
        self.assertEqual(json.loads((history / "01.json").read_text())["variant"], "01")
        self.assertEqual(self.choice()["variant"], "05")
        printed, code = run_cli("variants", "pick", "post", "01", "--prune")
        self.assertEqual(code, 0, printed)
        self.assertEqual(sorted(p.name for p in history.iterdir()), ["01.json", "02.json"])

    def test_the_old_choice_file_still_guards_the_text(self) -> None:
        self.variant(1)
        self.read_all({1: 9})
        run_cli("variants", "pick", "post", "01")
        choice = self.choice()
        legacy = {key: choice[key] for key in ("variant", "read", "hidden")}
        (self.root / "out/post/variants/choice.json").write_text(json.dumps(legacy))
        printed, code = run_cli("check", "post")
        self.assertEqual(code, 0, printed)
        drafts = self.root / "content/drafts/post/copy.json"
        copy = json.loads(drafts.read_text())
        copy["hook"] = "Another hook?"
        drafts.write_text(json.dumps(copy))
        printed, code = run_cli("check", "post")
        self.assertIn("is not the variant 01 the readers read", str(code))

    def test_a_choice_whose_revision_is_not_its_text_stops(self) -> None:
        self.variant(1)
        self.read_all({1: 9})
        run_cli("variants", "pick", "post", "01")
        choice = self.choice()
        choice["read"]["hook"] = "Edited by hand?"
        (self.root / "out/post/variants/choice.json").write_text(json.dumps(choice))
        printed, code = run_cli("check", "post")
        self.assertIn("choice.json of post does not hold", str(code))

    def test_unpick_undoes_the_choice_and_keeps_it_in_the_history(self) -> None:
        printed, code = run_cli("variants", "unpick", "post")
        self.assertIn("no variant of post is picked", str(code))
        self.variant(1)
        self.read_all({1: 9})
        run_cli("variants", "pick", "post", "01")
        drafts = self.root / "content/drafts/post/copy.json"
        copy = json.loads(drafts.read_text())
        copy["hook"] = "Another hook?"
        drafts.write_text(json.dumps(copy))
        printed, code = run_cli("variants", "unpick", "post")
        self.assertEqual(code, 0, printed)
        self.assertFalse((self.root / "out/post/variants/choice.json").exists())
        undone = json.loads((self.root / "out/post/variants/choices/01.json").read_text())
        self.assertEqual(undone["variant"], "01")
        self.assertIn("undone", undone)
        self.assertEqual(json.loads(drafts.read_text())["hook"], "Another hook?")
        printed, code = run_cli("check", "post")
        self.assertEqual(code, 0, printed)

    def test_an_unknown_option_of_pick_stops(self) -> None:
        self.variant(1)
        self.read_all({1: 9})
        printed, code = run_cli("variants", "pick", "post", "01", "--force")
        self.assertIn("«--force» is not an option, they are --prune", str(code))
        self.assertFalse((self.root / "out/post/variants/choice.json").exists())

    def test_a_reason_is_never_an_option_and_the_history_never_overwrites(self) -> None:
        self.variant(1)
        self.variant(5)
        self.read_all({1: 9, 5: 8})
        printed, code = run_cli("variants", "pick", "post", "05", "--below", "--prune")
        self.assertIn("«--below» is not an option", str(code))
        run_cli("variants", "pick", "post", "01")
        run_cli("variants", "pick", "post", "05", "--below", self.REASON)
        run_cli("variants", "pick", "post", "01")
        history = self.root / "out/post/variants/choices"
        (history / "01.json").unlink()
        run_cli("variants", "pick", "post", "05", "--below", self.REASON)
        self.assertEqual(sorted(p.name for p in history.iterdir()), ["02.json", "03.json"])
        self.assertEqual(json.loads((history / "03.json").read_text())["variant"], "01")
