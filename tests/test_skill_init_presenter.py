"""The presenter status script of the `init-presenter` skill
(skills/init-presenter/scripts/presenter_status.py, #93): given a project root (or the JSON of
`reelforge info --json`), it checks the steps of a presenter in order (character, the base prompt
and the `[presenter]` table, the base outfit poses, the expressions, the guide, the talking poses
with mouths and eyelids, the voice) and reports each as done, missing or broken with the reason,
then the next step. `--json` gives the same for the skill. Exit 0 complete, 1 a step missing or
broken, 2 a project it cannot read.

The tests build fake projects stopped at each step and read only the script's output and exit
code."""

import contextlib
import importlib
import io
import json
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "init-presenter" / "SKILL.md"
SCRIPT = ROOT / "skills" / "init-presenter" / "scripts" / "presenter_status.py"
sys.path.insert(0, str(SCRIPT.parent))
presenter_status = importlib.import_module("presenter_status")
hear_voice = importlib.import_module("hear_voice")

STEPS = ["character", "presenter", "base-outfit", "expressions", "guide", "talking", "voice"]
POSES = ["explain", "point", "wave"]
EXPRESSIONS = [["happy", "sad"]]
KNOWLEDGE = {
    "presenter_character": "brand/knowledge/presenter-character.md",
    "presenter_prompts": "brand/knowledge/presenter-prompts.md",
    "presenter_guide": "brand/knowledge/presenter-guide.md",
    "speech_voice": "brand/knowledge/speech-voice.toml",
}
VOICE = 'name = "Ada"\n\n[elevenlabs]\nvoice_id = "abc123"\n'
# What `reelforge import-mascot <mascot folder> base` prints: the outfit folder, what each pose
# became, then the values to paste into brand.toml (#100, with the expressions of #101).
IMPORT_SUMMARY = """brand/presenter/base
talking: idle (mouths and eyelids)
talking: explain (mouths and eyelids)
plain: walk (no mouths)

# paste into brand.toml, beside folder and base_outfit:
[presenter]
poses = ["idle", "explain", "walk"]
expressions = [["happy", "surprised"]]

[presenter.talking]
base = ["idle", "explain"]
"""


def toml_value(value: object) -> str:
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(item) for item in value) + "]"
    return json.dumps(value)


def toml(tables: dict[str, dict]) -> str:
    """A TOML file from `{table name: {key: value}}`, values strings or (nested) lists of them."""
    lines = []
    for name, table in tables.items():
        lines.append(f"[{name}]")
        lines += [f"{key} = {toml_value(value)}" for key, value in table.items()]
        lines.append("")
    return "\n".join(lines)


class PresenterStatusTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.presenter: dict | None = {
            "folder": "brand/presenter",
            "base_outfit": "base",
            "poses": list(POSES),
            "expressions": [list(sheet) for sheet in EXPRESSIONS],
        }
        self.talking: dict | None = {"base": ["explain"]}
        self.knowledge = dict(KNOWLEDGE)
        self.speech = "elevenlabs"
        self.complete()

    # The fake project.

    @property
    def outfit(self) -> Path:
        return self.root / "brand" / "presenter" / "base"

    def complete(self) -> None:
        """Every file of a complete presenter: knowledge files, poses, expressions, fit files."""
        for path in KNOWLEDGE.values():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text("# notes\n")
        (self.root / KNOWLEDGE["speech_voice"]).write_text(VOICE)
        self.outfit.mkdir(parents=True)
        for name in POSES + [name for sheet in EXPRESSIONS for name in sheet]:
            (self.outfit / f"{name}.png").write_bytes(b"png")
        self.fit("explain")

    def fit(self, pose: str, mouths: bool = True, eyelids: bool = True) -> None:
        data: dict = {}
        if mouths:
            data["mouths"] = {"closed": {"file": f"mouths/{pose}/closed.png"}}
        if eyelids:
            data["eyelids"] = {"file": f"eyelids/{pose}.png"}
        (self.outfit / f"mouth-fit-{pose}.json").write_text(json.dumps(data))

    def write(self) -> None:
        config = {"folders": {"brand": "brand"}}
        if self.speech is not None:
            config["providers"] = {"speech": self.speech}
        (self.root / "reelforge.toml").write_text(toml(config))
        tables: dict[str, dict] = {"identity": {"name": "Test"}}
        if self.presenter is not None:
            tables["presenter"] = self.presenter
            if self.talking is not None:
                tables["presenter.talking"] = self.talking
        tables["knowledge"] = self.knowledge
        (self.root / "brand" / "brand.toml").write_text(toml(tables))

    # Running the script.

    def run_script(self, *args: str, target: str | None = None) -> tuple[int, str]:
        self.write()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = presenter_status.main([target or str(self.root), *args])
        return code, out.getvalue()

    def json_out(self) -> tuple[int, dict]:
        code, out = self.run_script("--json")
        return code, json.loads(out)

    def statuses(self) -> dict[str, str]:
        return {step["step"]: step["status"] for step in self.json_out()[1]["steps"]}

    def step(self, name: str) -> dict:
        return next(step for step in self.json_out()[1]["steps"] if step["step"] == name)

    # The tests.

    def test_a_complete_presenter_is_done_in_every_step(self) -> None:
        code, out = self.run_script()
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertEqual([line.split()[:2] for line in lines[:-1]], [["done", s] for s in STEPS])
        self.assertEqual(lines[-1], "complete")

    def test_json_gives_every_step_in_order_and_the_next_one(self) -> None:
        (self.outfit / "wave.png").unlink()
        code, data = self.json_out()
        self.assertEqual(code, 1)
        self.assertEqual(data["complete"], False)
        self.assertEqual(data["next"], "base-outfit")
        self.assertEqual([step["step"] for step in data["steps"]], STEPS)
        self.assertEqual(
            data["steps"][2],
            {
                "step": "base-outfit",
                "status": "missing",
                "reason": "no PNG for wave in brand/presenter/base",
            },
        )
        self.assertEqual(data["steps"][0], {"step": "character", "status": "done", "reason": None})

    def test_json_of_a_complete_presenter(self) -> None:
        code, data = self.json_out()
        self.assertEqual(code, 0)
        self.assertEqual(data["complete"], True)
        self.assertIsNone(data["next"])

    def test_no_knowledge_files_stop_at_the_character(self) -> None:
        self.knowledge = {}
        code, out = self.run_script()
        self.assertEqual(code, 1)
        lines = out.splitlines()
        self.assertEqual(
            lines[0], "missing  character  presenter_character is not declared in [knowledge]"
        )
        self.assertEqual(
            lines[1], "missing  presenter  presenter_prompts is not declared in [knowledge]"
        )
        self.assertEqual(lines[-1], "next: character")

    def test_a_declared_knowledge_file_that_does_not_exist_is_missing(self) -> None:
        (self.root / KNOWLEDGE["presenter_character"]).unlink()
        self.assertEqual(
            self.step("character")["reason"],
            "presenter_character: brand/knowledge/presenter-character.md does not exist",
        )

    def test_a_presenter_table_missing_a_field_is_the_presenter_step(self) -> None:
        del self.presenter["poses"]
        code, data = self.json_out()
        self.assertEqual(code, 1)
        self.assertEqual(data["next"], "presenter")
        self.assertEqual(data["steps"][1]["reason"], "[presenter] has no poses")
        # The steps that need the table wait for it; the others are checked on their own.
        statuses = {step["step"]: step["status"] for step in data["steps"]}
        self.assertEqual(statuses["base-outfit"], "missing")
        self.assertEqual(statuses["talking"], "missing")
        self.assertEqual(statuses["guide"], "done")
        self.assertEqual(statuses["voice"], "done")

    def test_an_existing_presenter_without_prompts_keeps_its_done_steps(self) -> None:
        del self.knowledge["presenter_prompts"]
        statuses = self.statuses()
        self.assertEqual(statuses["presenter"], "missing")
        self.assertEqual(statuses["base-outfit"], "done")
        self.assertEqual(statuses["talking"], "done")

    def test_no_presenter_table_is_the_presenter_step(self) -> None:
        self.presenter = None
        self.assertEqual(self.step("presenter")["reason"], "brand.toml has no [presenter] table")

    def test_poses_that_are_not_names_are_broken(self) -> None:
        self.presenter["poses"] = []
        self.assertEqual(self.step("presenter")["status"], "broken")

    def test_a_missing_pose_png_is_the_base_outfit_step(self) -> None:
        (self.outfit / "point.png").unlink()
        code, out = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("missing  base-outfit  no PNG for point in brand/presenter/base", out)
        self.assertEqual(out.splitlines()[-1], "next: base-outfit")

    def test_an_approved_sheet_not_cut_yet_is_named(self) -> None:
        for pose in POSES:
            (self.outfit / f"{pose}.png").unlink()
        (self.outfit / "foglio.webp").write_bytes(b"webp")
        self.assertIn(
            "the sheet foglio.webp is there: cut it with `reelforge outfit`",
            self.step("base-outfit")["reason"],
        )

    def test_a_missing_expression_is_the_expressions_step(self) -> None:
        (self.outfit / "sad.png").unlink()
        code, data = self.json_out()
        self.assertEqual(code, 1)
        self.assertEqual(data["next"], "expressions")
        self.assertEqual(
            data["steps"][3]["reason"], "sheet 1: no PNG for sad in the base outfit folder"
        )

    def test_an_approved_expression_sheet_not_cut_yet_is_named(self) -> None:
        for name in EXPRESSIONS[0]:
            (self.outfit / f"{name}.png").unlink()
        (self.outfit / "espressioni-1.webp").write_bytes(b"webp")
        self.assertEqual(
            self.step("expressions")["reason"],
            "sheet 1: no PNG for happy, sad in the base outfit folder (the sheet "
            "espressioni-1.webp is there: cut it with `reelforge expressions`)",
        )

    def test_no_expressions_declared_is_missing(self) -> None:
        del self.presenter["expressions"]
        self.assertEqual(
            self.step("expressions"),
            {
                "step": "expressions",
                "status": "missing",
                "reason": "[presenter] declares no expressions",
            },
        )

    def test_no_guide_is_the_guide_step(self) -> None:
        del self.knowledge["presenter_guide"]
        code, data = self.json_out()
        self.assertEqual(code, 1)
        self.assertEqual(data["next"], "guide")

    def test_no_talking_poses_is_the_talking_step(self) -> None:
        self.talking = None
        code, data = self.json_out()
        self.assertEqual(data["next"], "talking")
        self.assertEqual(data["steps"][5]["reason"], "[presenter.talking] names no talking poses")

    def test_a_talking_pose_without_a_fit_file_is_missing(self) -> None:
        self.talking = {"base": ["explain", "point"]}
        self.assertEqual(
            self.step("talking")["reason"],
            "base/point: no fit file mouth-fit-point.json (cut its mouths with `reelforge mouths`)",
        )

    def test_a_talking_pose_whose_fit_file_has_no_mouths(self) -> None:
        self.fit("explain", mouths=False)
        code, data = self.json_out()
        self.assertEqual(code, 1)
        self.assertEqual(data["next"], "talking")
        self.assertEqual(
            data["steps"][5]["reason"],
            "base/explain: no mouths in mouth-fit-explain.json (cut them with `reelforge mouths`)",
        )

    def test_a_talking_pose_whose_fit_file_has_no_eyelids(self) -> None:
        self.fit("explain", eyelids=False)
        self.assertEqual(
            self.step("talking"),
            {
                "step": "talking",
                "status": "missing",
                "reason": "base/explain: no eyelids in mouth-fit-explain.json "
                "(cut them with `reelforge eyelids`)",
            },
        )

    def test_an_imported_mascot_with_its_printed_values_is_done_up_to_the_guide(self) -> None:
        """The import branch of `base-outfit`: the outfit folder as `import-mascot` leaves it (a PNG
        per pose and expression, a fit file per talking pose, no sheet) and `[presenter]` and
        `[presenter.talking]` written from its summary."""
        for path in self.outfit.iterdir():
            path.unlink()
        printed = tomllib.loads(IMPORT_SUMMARY[IMPORT_SUMMARY.index("\n[presenter]\n") :])
        self.presenter.update(printed["presenter"])
        self.presenter.pop("talking")
        self.talking = printed["presenter"]["talking"]
        for name in ["idle", "explain", "walk", "happy", "surprised"]:
            (self.outfit / f"{name}.png").write_bytes(b"png")
        for pose in self.talking["base"]:
            self.fit(pose)
        statuses = self.statuses()
        for step in ("base-outfit", "expressions", "talking"):
            with self.subTest(step=step):
                self.assertEqual(statuses[step], "done", self.step(step))

    def test_a_fit_file_that_is_not_json_is_broken(self) -> None:
        (self.outfit / "mouth-fit-explain.json").write_text("{")
        self.assertEqual(self.step("talking")["status"], "broken")

    def test_a_talking_pose_not_among_the_poses_is_broken(self) -> None:
        self.talking = {"base": ["dance"]}
        self.assertEqual(
            self.step("talking"),
            {
                "step": "talking",
                "status": "broken",
                "reason": "talking pose «dance» is not among presenter.poses",
            },
        )

    def test_no_speech_voice_is_the_voice_step(self) -> None:
        del self.knowledge["speech_voice"]
        code, out = self.run_script()
        self.assertEqual(code, 1)
        self.assertIn("missing  voice  speech_voice is not declared in [knowledge]", out)
        self.assertEqual(out.splitlines()[-1], "next: voice")

    def test_a_speech_voice_without_the_provider_section(self) -> None:
        self.speech = "openai-compatible"
        self.assertEqual(
            self.step("voice"),
            {
                "step": "voice",
                "status": "missing",
                "reason": "speech_voice has no [openai-compatible] section",
            },
        )

    def test_the_speech_provider_defaults_to_elevenlabs(self) -> None:
        self.speech = None
        self.assertEqual(self.step("voice")["status"], "done")

    def test_a_speech_voice_still_holding_the_template_placeholder_is_broken(self) -> None:
        (self.root / KNOWLEDGE["speech_voice"]).write_text(
            'name = "Ada"\n[elevenlabs]\nvoice_id = "<the voice id>"\n'
        )
        self.assertEqual(
            self.step("voice"),
            {
                "step": "voice",
                "status": "broken",
                "reason": "speech_voice [elevenlabs]: voice_id still the template's",
            },
        )

    def test_a_provider_section_missing_a_setting_the_voice_skill_needs_is_broken(self) -> None:
        self.speech = "openai-compatible"
        (self.root / KNOWLEDGE["speech_voice"]).write_text(
            'name = "Ada"\n[openai-compatible]\nurl = "http://127.0.0.1:8880"\n'
        )
        self.assertEqual(
            self.step("voice"),
            {
                "step": "voice",
                "status": "broken",
                "reason": "speech_voice [openai-compatible]: model, voice missing",
            },
        )

    def test_a_speech_voice_without_the_voice_name_is_broken(self) -> None:
        (self.root / KNOWLEDGE["speech_voice"]).write_text('[elevenlabs]\nvoice_id = "abc123"\n')
        self.assertEqual(
            self.step("voice"),
            {"step": "voice", "status": "broken", "reason": "speech_voice: name missing"},
        )

    def test_a_speech_voice_that_is_not_toml_is_broken(self) -> None:
        (self.root / KNOWLEDGE["speech_voice"]).write_text("not = = toml")
        self.assertEqual(self.step("voice")["status"], "broken")

    def test_the_info_json_is_read_like_the_root(self) -> None:
        self.write()
        info = {
            "root": str(self.root),
            "brand": {"file": str(self.root / "brand" / "brand.toml"), "presenter": True},
            "providers": {"speech": "openai-compatible"},
        }
        path = self.root / "info.json"
        path.write_text(json.dumps(info))
        code, out = self.run_script("--json", target=str(path))
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["next"], "voice")
        self.assertEqual(
            data["steps"][6]["reason"], "speech_voice has no [openai-compatible] section"
        )

    def test_an_unreadable_project_exits_2(self) -> None:
        cases = {
            "no folder": str(self.root / "nowhere"),
            "not info json": str(self.root / "notes.txt"),
        }
        (self.root / "notes.txt").write_text("hello")
        for name, target in cases.items():
            with self.subTest(name=name):
                code, out = self.run_script(target=target)
                self.assertEqual(code, 2)
                self.assertTrue(out.strip())

    def test_a_broken_brand_toml_exits_2_with_its_path(self) -> None:
        self.write()
        (self.root / "brand" / "brand.toml").write_text("[presenter\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = presenter_status.main([str(self.root)])
        self.assertEqual(code, 2)
        self.assertIn("brand.toml", out.getvalue())

    def test_a_folder_without_reelforge_toml_exits_2(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = presenter_status.main([str(empty)])
        self.assertEqual(code, 2)
        self.assertIn("reelforge.toml: no such file", out.getvalue())

    def test_the_skill_runs_it_as_a_script(self) -> None:
        self.write()
        done = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.root), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["complete"])

    def test_it_uses_the_standard_library_and_the_voice_skill_scripts_only(self) -> None:
        voice_scripts = {path.stem for path in (ROOT / "skills" / "voice" / "scripts").glob("*.py")}
        for script in (SCRIPT, SCRIPT.parent / "hear_voice.py"):
            imports = re.findall(r"^(?:import|from) (\w+)", script.read_text(), re.MULTILINE)
            self.assertTrue(imports)
            for name in imports:
                with self.subTest(script=script.name, name=name):
                    self.assertIn(name, sys.stdlib_module_names | voice_scripts)

    def test_the_required_settings_are_the_voice_skill_adapters(self) -> None:
        self.assertEqual(
            presenter_status.SPEECH_REQUIRED,
            {"elevenlabs": ("voice_id",), "openai-compatible": ("model", "url", "voice")},
        )


class ImportBranchTest(unittest.TestCase):
    """The skill text of the import branch at `base-outfit` (#102): a Talking Explainer mascot the
    owner already has becomes the base outfit through `reelforge import-mascot`, without drawing."""

    def setUp(self) -> None:
        text = " ".join(SKILL.read_text().split())  # the wrapped lines as one
        self.skill = text
        self.step = text[text.index("## 4. Step `base-outfit`") : text.index("## 5. ")]

    def test_the_step_asks_for_a_mascot_and_names_the_command(self) -> None:
        self.assertIn("Talking Explainer mascot", self.step)
        self.assertIn("reelforge import-mascot <mascot folder> <base outfit>", self.step)

    def test_the_import_asks_for_no_image_credits(self) -> None:
        self.assertIn("The import draws nothing: no Image Provider credits", self.skill)
        self.assertIn("no credit prompt", self.step)

    def test_the_presenter_tables_are_written_from_the_printed_summary(self) -> None:
        for line in (
            "`[presenter]` and `[presenter.talking]` from the values it prints",
            "`poses` and, when printed, `expressions`",
            "keeping the poses of other outfits already there",
        ):
            with self.subTest(line=line):
                self.assertIn(line, self.step)

    def test_the_drawn_sheets_are_skipped(self) -> None:
        self.assertIn(
            "no base sheet, no expression sheet, no mouth or eyelid sheet is drawn", self.step
        )

    def test_an_existing_outfit_is_overwritten_only_when_the_owner_asks(self) -> None:
        self.assertIn("`--force` only when the owner asks", self.step)

    def test_the_character_prompts_and_guide_are_still_asked(self) -> None:
        self.assertIn("the guide and the voice are still made", self.step)


class HearVoiceTest(unittest.TestCase):
    """hear_voice.py (#96): the owner hears the voice before it is saved, so the test line is made
    from the draft voice file while `[knowledge]` does not declare it yet. The Speech Provider is a
    fake: no network, no credits."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.draft = self.root / "brand" / "knowledge" / "speech-voice.toml"
        self.draft.parent.mkdir(parents=True)
        self.draft.write_text(VOICE)
        # The project as `reelforge info --json` gives it: no speech_voice declared yet.
        self.info = {
            "root": str(self.root),
            "page": {"language": "en"},
            "providers": {"speech": "elevenlabs"},
            "brand": {"file": str(self.root / "brand" / "brand.toml")},
            "knowledge": {},
        }
        self.patch = mock.patch.object(hear_voice.settings, "info", lambda: self.info)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def run_script(self, *args: str) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            hear_voice.main([str(self.draft), *args])
        return out.getvalue()

    def test_show_reads_the_draft_voice_not_declared_yet(self) -> None:
        out = self.run_script("show")
        self.assertIn("voice: Ada", out)
        self.assertIn(f"settings: {self.draft.resolve()}", out)

    def test_take_speaks_with_the_draft_voice(self) -> None:
        spoken = []

        def speech(voice: object, text: str, seed: int) -> bytes:
            spoken.append((voice.speech.voice_id, text, seed))
            return b"mp3"

        with (
            mock.patch.object(hear_voice.voice.providers, "speech", speech),
            mock.patch.object(hear_voice.voice, "heard", lambda voice, path: None),
        ):
            out = self.run_script("take", str(self.root / "drafts"), "Hello there", "42")
        self.assertEqual(spoken, [("abc123", "Hello there", 42)])
        takes = list((self.root / "drafts" / "takes").glob("*-42.mp3"))
        self.assertEqual(len(takes), 1, out)
        self.assertIn(str(takes[0]), out)
        # The project is untouched: [knowledge] still does not declare the voice.
        self.assertEqual(self.info["knowledge"], {})

    def test_only_show_and_take_are_offered(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            hear_voice.main([str(self.draft), "lines", "script.json", "out"])
        self.assertIn("show", str(stop.exception))

    def test_a_draft_that_does_not_exist_stops_with_its_path(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            hear_voice.main([str(self.root / "nowhere.toml"), "show"])
        self.assertIn("nowhere.toml", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
