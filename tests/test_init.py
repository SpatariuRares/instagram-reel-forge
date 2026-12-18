"""`reelforge init` and `reelforge info` (#414): from an empty folder, init with the example brand
pack and the example source of facts (examples/ of the repo) leads to a composed and filled post;
init on a configured project changes no file; init from the answers writes a project the engine
reads; `info --json` is the resolved project the skills read, with the [knowledge] files and the
missing ones reported.

Every command runs in a temporary folder, as `python -m reelforge`. The fill runs without music
(ffmpeg is not in the CI), like the reference of the preview."""

import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import tomllib
import unittest
from importlib import metadata
from pathlib import Path

from reelforge import brand, brand_texts, config
from reelforge.brand import BrandError

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
POST = "compound-interest"


def files(folder: Path) -> dict[Path, bytes]:
    """Every file under `folder`, with its bytes."""
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class Project(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def reelforge(self, *argv: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "reelforge", *argv],
            cwd=cwd or self.root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def write_answers(self, answers: dict) -> Path:
        # Outside the project, which must stay empty when an answer is wrong.
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        file = folder / "answers.json"
        file.write_text(json.dumps(answers))
        return file

    def fill(self, post: str) -> subprocess.CompletedProcess:
        """`reelforge fill <post>` without music."""
        code = textwrap.dedent(
            f"""
            from unittest import mock
            from reelforge import cli, render
            with mock.patch.object(render, "music", lambda *_: None):
                cli.main(["fill", {post!r}])
            """
        )
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )

    def init_example(self, *extra: str) -> subprocess.CompletedProcess:
        """init with the example brand pack and the example source of facts."""
        source = (
            f"{sys.executable} {EXAMPLES / 'facts/from_file.py'} {EXAMPLES / 'facts/facts.json'}"
        )
        return self.reelforge(
            "init",
            "--language",
            "en",
            "--brand-from",
            str(EXAMPLES / "brand"),
            "--post-type",
            "explainer",
            "--facts-command",
            f"explainer={source}",
            *extra,
        )


class FirstPostTest(Project):
    def test_from_an_empty_folder_init_and_the_example_facts_lead_to_a_filled_post(self) -> None:
        done = self.init_example()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("wrote reelforge.toml", done.stdout)
        self.assertTrue((self.root / "brand/fonts/inter.woff2").is_file())
        self.assertIn('mark = "brand/mark.svg"', (self.root / "brand/brand.toml").read_text())

        done = self.reelforge("facts", "explainer", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        folder = self.root / "content/drafts" / POST
        facts = json.loads((folder / "facts.json").read_text())
        self.assertEqual(facts["name"], "Compound interest")
        self.assertEqual(len(facts["research"]), 1)

        shutil.copy(EXAMPLES / "posts" / POST / "copy.json", folder)
        done = self.reelforge("check", POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        done = self.fill(POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        for format in ("carousel", "reel"):
            with self.subTest(format=format):
                page = (self.root / "out" / POST / format / "index.html").read_text()
                self.assertIn('<html lang="en"', page)
                self.assertIn("Plain Money", page)
                self.assertIn("Interest on the interest", page)
                self.assertTrue(
                    (self.root / "out" / POST / format / "assets/fonts/inter.woff2").is_file()
                )
        self.assertFalse(list((self.root / "out").rglob("*.mp4")))

    def test_the_name_answer_replaces_the_name_of_the_copied_brand_pack(self) -> None:
        done = self.init_example("--name", "My Money")
        self.assertEqual(done.returncode, 0, done.stderr)
        pack = brand.load(self.root / "brand", self.root)
        self.assertEqual(pack.name, "My Money")
        self.assertEqual(pack.mark, self.root / "brand/mark.svg")

    def test_another_brand_folder_moves_the_paths_of_the_copied_pack(self) -> None:
        done = self.init_example("--brand-folder", "social/pack")
        self.assertEqual(done.returncode, 0, done.stderr)
        pack = brand.load(self.root / "social/pack", self.root)
        self.assertEqual(pack.tokens, self.root / "social/pack/tokens.css")
        self.assertTrue(pack.tokens.is_file())
        self.assertEqual(pack.knowledge["niche"], self.root / "social/pack/knowledge/niche.md")

    def test_brand_from_refuses_the_other_brand_answers(self) -> None:
        done = self.init_example("--mark", "logo.svg", "--presenter")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("drop mark, presenter", done.stderr)
        self.assertEqual(files(self.root), {})


class AnswersTest(Project):
    ANSWERS = {
        "language": "it",
        "formats": ["reel", "carousel"],
        "name": "Conti Chiari",
        "colors": {"background": "#ffffff", "text": "#000000", "accent": "#ff6600"},
        "presenter": True,
        "post_types": {
            "explainer": {"model": "explainer"},
            "company": {"model": "explainer", "facts_command": ["python3", "facts.py"]},
        },
        "hashtags": ["#conti", "#soldi"],
        "emoji": False,
        "voice": "Frasi brevi, del tu.",
        "states": {"drafts": "bozze"},
    }

    def test_the_answers_make_a_project_the_engine_reads(self) -> None:
        done = self.reelforge("init", "--answers", str(self.write_answers(self.ANSWERS)))
        self.assertEqual(done.returncode, 0, done.stderr)
        project = config.load(self.root)
        self.assertEqual(project.language, "it")
        self.assertEqual(project.formats, ("reel", "carousel"))
        self.assertEqual(project.states, ("bozze", "approved", "published"))
        self.assertEqual(project.post_types["company"].facts_command, ("python3", "facts.py"))
        self.assertIsNone(project.post_types["explainer"].facts_command)
        pack = brand.load(project.brand, self.root)
        self.assertEqual(pack.name, "Conti Chiari")
        self.assertIsNotNone(pack.presenter)
        self.assertEqual(pack.presenter.roles["greet"], "hello")
        self.assertIn("--color-accent: #ff6600;", pack.tokens.read_text())
        texts = brand_texts.load(project.brand)
        self.assertEqual(texts.hashtags, ("#conti", "#soldi"))
        self.assertFalse(texts.emoji)
        self.assertIn("Frasi brevi, del tu.", texts.voice.read_text())
        # What the answers did not give is left to do, by name.
        self.assertIn("put the display font, a woff2, at brand/fonts/display.woff2", done.stdout)
        self.assertIn("draw the presenter", done.stdout)

    def test_without_a_mark_init_writes_no_mark_and_info_reports_none(self) -> None:
        done = self.reelforge("init", "--answers", str(self.write_answers(self.ANSWERS)))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(
            "mark", tomllib.loads((self.root / "brand/brand.toml").read_text())["identity"]
        )
        self.assertFalse((self.root / "brand/mark.svg").exists())
        self.assertNotIn("logo", done.stdout)
        self.assertIsNone(brand.load(self.root / "brand", self.root).mark)
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        self.assertNotIn("mark", json.loads(done.stdout)["brand"])

    def test_a_mark_answer_is_written_as_given(self) -> None:
        (self.root / "logo.svg").write_text('<svg viewBox="0 0 1 1"></svg>')
        answers = dict(self.ANSWERS, mark="logo.svg")
        done = self.reelforge("init", "--answers", str(self.write_answers(answers)))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(brand.load(self.root / "brand", self.root).mark, self.root / "logo.svg")

    def test_a_page_with_a_presenter_is_sent_to_the_init_presenter_skill(self) -> None:
        done = self.reelforge("init", "--answers", str(self.write_answers(self.ANSWERS)))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(
            "draw the presenter with the init-presenter skill: one PNG per pose in "
            "brand/presenter/base/ (present, hello, explain, point, think, celebrate)",
            done.stdout,
        )

    def test_a_flag_wins_over_the_answers_file(self) -> None:
        answers = self.write_answers(self.ANSWERS)
        done = self.reelforge(
            "init", "--answers", str(answers), "--language", "en", "--no-presenter"
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(config.load(self.root).language, "en")
        self.assertIsNone(brand.load(self.root / "brand", self.root).presenter)
        # A page without a presenter can add one later with the init-presenter skill.
        self.assertIn("init-presenter", done.stdout)

    def test_a_wrong_answer_stops_with_the_reason_and_writes_nothing(self) -> None:
        cases = {
            "fr": ({"language": "fr", "name": "X"}, "language is the content language"),
            "no name": ({"language": "en"}, "name is the brand name"),
            "format": ({"language": "en", "name": "X", "formats": ["story"]}, "formats is a list"),
            "hashtag": ({"language": "en", "name": "X", "hashtags": ["nope"]}, "hashtags is"),
            "colour": ({"language": "en", "name": "X", "colors": {"text": "red"}}, "colors.text"),
            "unknown": (
                {"language": "en", "name": "X", "music": "a.mp3"},
                "unknown answers: music",
            ),
        }
        for case, (answers, reason) in cases.items():
            with self.subTest(case=case):
                done = self.reelforge("init", "--answers", str(self.write_answers(answers)))
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(reason, done.stderr)
                self.assertNotIn("Traceback", done.stderr)
                self.assertEqual(files(self.root), {})

    def test_a_file_in_the_way_stops_init_and_nothing_is_written(self) -> None:
        (self.root / "brand").mkdir()
        (self.root / "brand/voice.md").write_text("mine")
        done = self.reelforge("init", "--language", "en", "--name", "X")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("brand/voice.md", done.stderr)
        self.assertEqual(files(self.root), {Path("brand/voice.md"): b"mine"})


class ProvidersTest(Project):
    DEFAULTS = {
        "speech": "elevenlabs",
        "transcription": "openai-compatible",
        "images": "codex",
        "renderer": "hyperframes",
    }

    def written_providers(self) -> dict:
        return tomllib.loads((self.root / "reelforge.toml").read_text())["providers"]

    def test_without_provider_answers_every_kind_takes_its_default(self) -> None:
        done = self.reelforge("init", "--language", "en", "--name", "X")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.written_providers(), self.DEFAULTS)
        self.assertEqual(list(self.written_providers()), list(self.DEFAULTS))
        self.assertEqual(config.load(self.root).providers, self.DEFAULTS)

    def test_the_answers_file_chooses_the_providers(self) -> None:
        answers = self.write_answers(
            {"language": "en", "name": "X", "providers": {"speech": "openai-compatible"}}
        )
        done = self.reelforge("init", "--answers", str(answers))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.written_providers(), self.DEFAULTS | {"speech": "openai-compatible"})
        self.assertEqual(config.load(self.root).providers["speech"], "openai-compatible")

    def test_a_provider_flag_wins_over_the_answers_file(self) -> None:
        answers = self.write_answers(
            {"language": "en", "name": "X", "providers": {"speech": "openai-compatible"}}
        )
        done = self.reelforge(
            "init",
            "--answers",
            str(answers),
            "--speech",
            "elevenlabs",
            "--transcription",
            "openai-compatible",
            "--images",
            "codex",
            "--renderer",
            "hyperframes",
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.written_providers(), self.DEFAULTS)

    def test_openai_compatible_images_write_their_settings_and_the_project_loads(self) -> None:
        answers = self.write_answers(
            {
                "language": "en",
                "name": "X",
                "providers": {"images": "openai-compatible"},
                "images_settings": {
                    "url": "http://localhost:1",
                    "model": "gpt-image-1",
                    "key_env": "IMAGES_API_KEY",
                },
            }
        )
        done = self.reelforge(
            "init",
            "--answers",
            str(answers),
            "--images-url",
            "http://localhost:8080",
            "--images-size",
            "1024x1024",
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        written = tomllib.loads((self.root / "reelforge.toml").read_text())
        self.assertEqual(
            written["images"],
            {
                "openai-compatible": {
                    "url": "http://localhost:8080",
                    "model": "gpt-image-1",
                    "key_env": "IMAGES_API_KEY",
                    "size": "1024x1024",
                }
            },
        )
        project = config.load(self.root)
        self.assertEqual(project.providers["images"], "openai-compatible")
        self.assertEqual(
            project.image_settings,
            config.ImageSettings(
                url="http://localhost:8080",
                model="gpt-image-1",
                key_env="IMAGES_API_KEY",
                size="1024x1024",
            ),
        )

    def test_openai_compatible_images_without_their_settings_stop_and_write_nothing(self) -> None:
        done = self.reelforge(
            "init",
            "--language",
            "en",
            "--name",
            "X",
            "--images",
            "openai-compatible",
            "--images-url",
            "http://localhost:8080",
        )
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(
            done.stderr,
            "reelforge init: images is openai-compatible, whose settings (images_settings, or "
            "the --images-<setting> flags) lack model (the image model of the server) and "
            "key_env (the name of the variable with the key)\n",
        )
        self.assertEqual(files(self.root), {})

    def test_the_to_do_names_the_voice_file_section_of_the_speech_provider(self) -> None:
        cases = {
            "default": ([], "elevenlabs"),
            "chosen": (["--speech", "openai-compatible"], "openai-compatible"),
        }
        for case, (argv, section) in cases.items():
            with self.subTest(case=case):
                root = Path(tempfile.mkdtemp())
                self.addCleanup(shutil.rmtree, root)
                done = self.reelforge("init", "--language", "en", "--name", "X", *argv, cwd=root)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(
                    f"- for the voice of the reels: {config.voice_file_section(section)} (for "
                    "example brand/knowledge/speech-voice.toml; template: "
                    "skills/voice/speech-voice.toml of the plugin)\n",
                    done.stdout,
                )
                self.assertIn(
                    "the brand pack voice file, the speech_voice key of [knowledge] in "
                    f"brand.toml, needs the section [{section}] with ",
                    done.stdout,
                )

    def test_the_provider_flags_name_the_kinds_by_their_glossary_terms(self) -> None:
        done = self.reelforge("init", "--help")
        self.assertEqual(done.returncode, 0, done.stderr)
        help_text = " ".join(done.stdout.split())
        for term in ("Speech Provider", "Transcription Provider", "Image Provider", "Renderer"):
            with self.subTest(term=term):
                self.assertIn(f"the {term}", help_text)
        for raw in ("the speech Provider", "the images Provider", "the renderer Provider"):
            with self.subTest(raw=raw):
                self.assertNotIn(raw, help_text)

    def test_an_images_flag_drops_the_settings_of_the_file_choice(self) -> None:
        answers = self.write_answers(
            {
                "language": "en",
                "name": "X",
                "providers": {"images": "openai-compatible"},
                "images_settings": {
                    "url": "http://localhost:1",
                    "model": "gpt-image-1",
                    "key_env": "IMAGES_API_KEY",
                },
            }
        )
        done = self.reelforge("init", "--answers", str(answers), "--images", "codex")
        self.assertEqual(done.returncode, 0, done.stderr)
        written = tomllib.loads((self.root / "reelforge.toml").read_text())
        self.assertEqual(written["providers"]["images"], "codex")
        self.assertNotIn("images", written)
        self.assertIsNone(config.load(self.root).image_settings)

    def test_init_offers_agy_as_the_image_provider(self) -> None:
        done = self.reelforge("init", "--language", "en", "--name", "X", "--images", "agy")
        self.assertEqual(done.returncode, 0, done.stderr)
        written = tomllib.loads((self.root / "reelforge.toml").read_text())
        self.assertEqual(written["providers"]["images"], "agy")
        self.assertNotIn("images", written)
        self.assertEqual(config.load(self.root).image_providers, ("agy",))

    def test_init_takes_one_image_provider_and_writes_nothing_with_a_list(self) -> None:
        answers = self.write_answers(
            {"language": "en", "name": "X", "providers": {"images": ["agy", "codex"]}}
        )
        done = self.reelforge("init", "--answers", str(answers))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(
            done.stderr,
            "reelforge init: providers.images takes one Image Provider here: add the others "
            "later to providers.images of reelforge.toml, in order of preference\n",
        )
        self.assertEqual(files(self.root), {})

    def test_an_empty_or_non_string_image_setting_stops_in_init(self) -> None:
        cases = {
            "empty": ("", "url", "the address of the server, without /v1"),
            "number": (5, "model", "the image model of the server"),
            "optional": (" ", "size", "the size of the images, like 1024x1024"),
        }
        for case, (value, key, what) in cases.items():
            with self.subTest(case=case):
                settings = {"url": "http://x", "model": "m", "key_env": "K"} | {key: value}
                answers = self.write_answers(
                    {
                        "language": "en",
                        "name": "X",
                        "providers": {"images": "openai-compatible"},
                        "images_settings": settings,
                    }
                )
                done = self.reelforge("init", "--answers", str(answers))
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(
                    done.stderr,
                    f"reelforge init: images_settings.{key} ({what}) is a non-empty string\n",
                )
                self.assertEqual(files(self.root), {})

    def test_image_settings_that_are_not_a_table_of_its_settings_stop_in_init(self) -> None:
        for case, settings in {
            "unknown key": {"host": "h"},
            "extra key": {"url": "u", "x": "y"},
        }.items():
            with self.subTest(case=case):
                answers = self.write_answers(
                    {
                        "language": "en",
                        "name": "X",
                        "providers": {"images": "openai-compatible"},
                        "images_settings": settings,
                    }
                )
                done = self.reelforge("init", "--answers", str(answers))
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(
                    done.stderr,
                    "reelforge init: images_settings is a table with url, model, key_env, size\n",
                )
                self.assertEqual(files(self.root), {})

    def test_image_settings_for_a_provider_without_settings_stop_and_write_nothing(self) -> None:
        done = self.reelforge(
            "init", "--language", "en", "--name", "X", "--images-url", "http://localhost:8080"
        )
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(
            done.stderr,
            "reelforge init: images_settings are the settings of openai-compatible, but images "
            "is codex, which has none\n",
        )
        self.assertEqual(files(self.root), {})

    def test_an_unknown_kind_or_name_stops_with_the_accepted_ones_and_writes_nothing(self) -> None:
        cases = {
            "kind in the file": (
                ["--answers", str(self.write_answers({"providers": {"music": "suno"}}))],
                "providers.music is not a kind of Provider: the kinds are speech, transcription, "
                "images, renderer",
            ),
            "name in the file": (
                ["--answers", str(self.write_answers({"providers": {"speech": "google"}}))],
                "providers.speech is «google», but the engine knows only elevenlabs, "
                "openai-compatible",
            ),
            "name in a flag": (
                ["--renderer", "remotion"],
                "providers.renderer is «remotion», but the engine knows only hyperframes",
            ),
        }
        for case, (argv, reason) in cases.items():
            with self.subTest(case=case):
                done = self.reelforge("init", "--language", "en", "--name", "X", *argv)
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(done.stderr, f"reelforge init: {reason}\n")
                self.assertEqual(files(self.root), {})


class ConfiguredTest(Project):
    def test_init_on_a_configured_project_prints_it_and_changes_no_file(self) -> None:
        self.assertEqual(self.init_example().returncode, 0)
        (self.root / "posts").mkdir()
        before = files(self.root)
        for cwd in (self.root, self.root / "posts"):
            with self.subTest(cwd=cwd):
                done = self.reelforge("init", "--language", "it", "--name", "Other", cwd=cwd)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("already exists: init changes no file", done.stdout)
                self.assertIn('language = "en"', done.stdout)
                self.assertIn('name = "Plain Money"', done.stdout)
                self.assertEqual(files(self.root), before)


class InfoTest(Project):
    def test_info_json_is_the_resolved_project(self) -> None:
        # The three formats, as init wrote them before the Page Type Presets.
        self.assertEqual(self.init_example("--formats", "reel,carousel,image").returncode, 0)
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        found = json.loads(done.stdout)
        root = str(self.root)
        self.assertEqual(found["info_version"], 1)
        self.assertEqual(found["root"], root)
        self.assertEqual(found["config"], f"{root}/reelforge.toml")
        self.assertEqual(
            found["folders"],
            {
                "content": f"{root}/content",
                "renders": f"{root}/out",
                "examples": f"{root}/examples",
                "brand": f"{root}/brand",
                "reference": None,
            },
        )
        self.assertEqual(
            found["states"]["drafts"], {"name": "drafts", "path": f"{root}/content/drafts"}
        )
        self.assertEqual(list(found["states"]), ["drafts", "approved", "published"])
        # The page as before the Page Type Presets, plus the preset (PageTypeTest).
        self.assertEqual(
            {key: value for key, value in found["page"].items() if key != "preset"},
            {"type": "educational", "language": "en", "formats": ["reel", "carousel", "image"]},
        )
        self.assertIn("preset", found["page"])
        self.assertEqual(found["post_types"]["explainer"]["model"], "explainer")
        self.assertEqual(found["post_types"]["explainer"]["facts_command"][0], sys.executable)
        self.assertEqual(
            found["brand"],
            {
                "name": "Plain Money",
                "file": f"{root}/brand/brand.toml",
                "voice": f"{root}/brand/voice.md",
                "presenter": False,
                "layouts": {},
                "min_compositions": None,
            },
        )
        self.assertEqual(
            found["knowledge"],
            {
                "voice": {"path": f"{root}/brand/voice.md", "exists": True},
                "niche": {"path": f"{root}/brand/knowledge/niche.md", "exists": True},
            },
        )

    def test_apart_from_the_preset_an_educational_project_gives_the_info_of_before(self) -> None:
        # The project init wrote before the Page Type Presets: the three formats.
        self.assertEqual(self.init_example("--formats", "reel,carousel,image").returncode, 0)
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        found = json.loads(done.stdout)
        del found["page"]["preset"]
        root = str(self.root)
        # Every field of `info --json` before the Page Type Presets, with its value.
        self.assertEqual(
            found,
            {
                "info_version": 1,
                "engine": metadata.version("instagram-reel-forge"),
                "root": root,
                "config": f"{root}/reelforge.toml",
                "folders": {
                    "content": f"{root}/content",
                    "renders": f"{root}/out",
                    "examples": f"{root}/examples",
                    "brand": f"{root}/brand",
                    "reference": None,
                },
                "states": {
                    "drafts": {"name": "drafts", "path": f"{root}/content/drafts"},
                    "approved": {"name": "approved", "path": f"{root}/content/approved"},
                    "published": {"name": "published", "path": f"{root}/content/published"},
                },
                "page": {
                    "type": "educational",
                    "language": "en",
                    "formats": ["reel", "carousel", "image"],
                },
                "post_types": {
                    "explainer": {
                        "model": "explainer",
                        "facts_command": [
                            sys.executable,
                            str(EXAMPLES / "facts/from_file.py"),
                            str(EXAMPLES / "facts/facts.json"),
                        ],
                    }
                },
                "providers": {
                    "speech": "elevenlabs",
                    "transcription": "openai-compatible",
                    "images": "codex",
                    "renderer": "hyperframes",
                },
                "image_providers": ["codex"],
                "provider_settings": {},
                "brand": {
                    "name": "Plain Money",
                    "file": f"{root}/brand/brand.toml",
                    "voice": f"{root}/brand/voice.md",
                    "presenter": False,
                    "layouts": {},
                    "min_compositions": None,
                },
                "knowledge": {
                    "voice": {"path": f"{root}/brand/voice.md", "exists": True},
                    "niche": {"path": f"{root}/brand/knowledge/niche.md", "exists": True},
                },
                "reader_test": None,
            },
        )

    def test_info_shows_the_provider_of_each_kind(self) -> None:
        self.assertEqual(self.init_example().returncode, 0)
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            json.loads(done.stdout)["providers"],
            {
                "speech": "elevenlabs",
                "transcription": "openai-compatible",
                "images": "codex",
                "renderer": "hyperframes",
            },
        )
        settings = self.root / "reelforge.toml"
        speech = 'speech = "elevenlabs"'
        settings.write_text(settings.read_text().replace(speech, 'speech = "openai-compatible"'))
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["providers"]["speech"], "openai-compatible")
        # The same, for people.
        done = self.reelforge("info")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("provider speech: openai-compatible", done.stdout)
        self.assertIn("provider renderer: hyperframes", done.stdout)
        # A name the engine does not know stops the command with one line.
        settings.write_text(
            settings.read_text().replace('speech = "openai-compatible"', 'speech = "google"')
        )
        done = self.reelforge("info", "--json")
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(done.stdout, "")
        self.assertEqual(
            done.stderr,
            f"{settings}: providers.speech is «google», but the engine knows only elevenlabs, "
            "openai-compatible\n",
        )

    def test_a_missing_knowledge_file_is_reported_and_info_still_answers(self) -> None:
        self.assertEqual(self.init_example().returncode, 0)
        pack = self.root / "brand/brand.toml"
        pack.write_text(
            pack.read_text()
            + 'lessons = "content/lessons.md"\nvoice = "brand/knowledge/presenter.md"\n'
        )
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        knowledge = json.loads(done.stdout)["knowledge"]
        root = str(self.root)
        self.assertEqual(
            knowledge,
            {
                "voice": {"path": f"{root}/brand/knowledge/presenter.md", "exists": False},
                "niche": {"path": f"{root}/brand/knowledge/niche.md", "exists": True},
                "lessons": {"path": f"{root}/content/lessons.md", "exists": False},
            },
        )
        self.assertIn(f"knowledge.lessons: {root}/content/lessons.md does not exist", done.stderr)
        self.assertIn("knowledge.voice:", done.stderr)
        # The same, for people.
        done = self.reelforge("info")
        self.assertEqual(done.returncode, 0)
        self.assertIn(f"knowledge lessons: {root}/content/lessons.md", done.stdout)
        self.assertIn("lessons", done.stderr)

    def test_without_a_config_info_stops_with_one_line(self) -> None:
        done = self.reelforge("info", "--json")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("reelforge.toml is missing", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(done.stdout, "")


class PageTypeTest(Project):
    """The Page Type Preset: the page type of reelforge.toml resolved into what it switches, seen
    in `info --json` and used by init for its defaults."""

    # The educational preset, as the spec of the page types gives it: today's behaviour.
    EDUCATIONAL = {
        "model": "explainer",
        "post_type": "explainer",
        "formats": ["reel", "carousel"],
        "critiques": ["copywriter", "substance", "find-meme", "director", "reel-critic"],
        "metric": "saves",
    }
    # The promotional preset, as the spec of the page types gives it.
    PROMOTIONAL = {
        "model": "promo",
        "post_type": "promo",
        "formats": ["reel", "carousel"],
        "critiques": ["copywriter", "substance", "director", "reel-critic"],
        "metric": "profile_visits",
    }

    def info(self) -> dict:
        done = self.reelforge("info", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_info_gives_the_educational_preset(self) -> None:
        self.assertEqual(self.init_example().returncode, 0)
        preset = self.info()["page"]["preset"]
        self.assertEqual({key: preset[key] for key in self.EDUCATIONAL}, self.EDUCATIONAL)
        self.assertEqual(
            list(preset),
            ["description", "model", "post_type", "formats", "critiques", "copy_rules", "metric"],
        )
        self.assertTrue(preset["copy_rules"])
        self.assertTrue(all(isinstance(rule, str) and rule for rule in preset["copy_rules"]))
        self.assertTrue(preset["description"])
        self.assertNotIn("\n", preset["description"])

    def test_info_gives_the_promotional_preset(self) -> None:
        self.assertEqual(self.init_example("--page-type", "promotional").returncode, 0)
        page = self.info()["page"]
        self.assertEqual(page["type"], "promotional")
        preset = page["preset"]
        self.assertEqual({key: preset[key] for key in self.PROMOTIONAL}, self.PROMOTIONAL)
        self.assertTrue(any("CTA" in rule for rule in preset["copy_rules"]))
        self.assertTrue(preset["description"])
        self.assertNotIn("\n", preset["description"])
        # init offers it with that description.
        done = self.reelforge("init", "--help", cwd=self.write_answers({}).parent)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f"promotional: {preset['description']}", " ".join(done.stdout.split()))

    def test_init_writes_the_promotional_formats_and_post_type(self) -> None:
        answers = {"language": "en", "name": "X", "page_type": "promotional"}
        ways = {
            "answers": ("--answers", str(self.write_answers(answers))),
            "flag": ("--language", "en", "--name", "X", "--page-type", "promotional"),
        }
        for way, argv in ways.items():
            with self.subTest(way=way):
                for path in self.root.iterdir():
                    shutil.rmtree(path) if path.is_dir() else path.unlink()
                done = self.reelforge("init", *argv)
                self.assertEqual(done.returncode, 0, done.stderr)
                written = tomllib.loads((self.root / "reelforge.toml").read_text())
                self.assertEqual(written["page"]["type"], "promotional")
                self.assertEqual(written["page"]["formats"], ["reel", "carousel"])
                self.assertEqual(written["post_types"], {"promo": {"model": "promo"}})

    def test_without_page_formats_the_preset_formats_apply(self) -> None:
        self.assertEqual(self.init_example("--formats", "image").returncode, 0)
        settings = self.root / "reelforge.toml"
        self.assertEqual(self.info()["page"]["formats"], ["image"])
        settings.write_text(settings.read_text().replace('formats = ["image"]\n', ""))
        self.assertNotIn("formats", settings.read_text())
        self.assertEqual(self.info()["page"]["formats"], ["reel", "carousel"])

    def test_init_writes_the_formats_and_the_post_type_of_the_preset(self) -> None:
        answers = {"language": "en", "name": "X", "page_type": "educational"}
        ways = {
            "answers": ("--answers", str(self.write_answers(answers))),
            "flag": ("--language", "en", "--name", "X", "--page-type", "educational"),
        }
        for way, argv in ways.items():
            with self.subTest(way=way):
                for path in self.root.iterdir():
                    shutil.rmtree(path) if path.is_dir() else path.unlink()
                done = self.reelforge("init", *argv)
                self.assertEqual(done.returncode, 0, done.stderr)
                written = tomllib.loads((self.root / "reelforge.toml").read_text())
                self.assertEqual(written["page"]["type"], "educational")
                self.assertEqual(written["page"]["formats"], ["reel", "carousel"])
                self.assertEqual(written["post_types"], {"explainer": {"model": "explainer"}})

    def test_init_writes_the_meme_formats_and_post_type_and_info_gives_the_meme_preset(
        self,
    ) -> None:
        done = self.reelforge("init", "--language", "en", "--name", "X", "--page-type", "meme")
        self.assertEqual(done.returncode, 0, done.stderr)
        written = tomllib.loads((self.root / "reelforge.toml").read_text())
        self.assertEqual(written["page"]["type"], "meme")
        self.assertEqual(written["page"]["formats"], ["image", "reel"])
        self.assertEqual(written["post_types"], {"meme": {"model": "meme"}})
        # The meme preset, as the spec of the page types gives it: no substance, there are no
        # facts; the hook is the punchline and the caption is short.
        preset = self.info()["page"]["preset"]
        self.assertEqual(
            {key: preset[key] for key in self.EDUCATIONAL},
            {
                "model": "meme",
                "post_type": "meme",
                "formats": ["image", "reel"],
                "critiques": ["copywriter", "find-meme", "director", "reel-critic"],
                "metric": "shares",
            },
        )
        rules = " ".join(preset["copy_rules"]).lower()
        self.assertIn("punchline", rules)
        self.assertIn("short", rules)
        self.assertTrue(preset["description"])
        self.assertNotIn("\n", preset["description"])

    def test_an_unknown_page_type_stops_with_one_line_naming_the_accepted_ones(self) -> None:
        self.assertEqual(self.init_example().returncode, 0)
        settings = self.root / "reelforge.toml"
        settings.write_text(settings.read_text().replace('type = "educational"', 'type = "news"'))
        done = self.reelforge("info", "--json")
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(done.stdout, "")
        self.assertEqual(
            done.stderr,
            f"{settings}: page.type is «news», but the engine can only make "
            "educational, meme, news-recap, promotional\n",
        )

    def test_init_refuses_an_unknown_page_type_and_writes_nothing(self) -> None:
        done = self.reelforge("init", "--language", "en", "--name", "X", "--page-type", "news")
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(
            done.stderr,
            "reelforge init: page_type is «news», but the engine makes "
            "educational, meme, news-recap, promotional\n",
        )
        self.assertEqual(files(self.root), {})

    def test_init_help_lists_the_page_types_with_their_description(self) -> None:
        self.assertEqual(self.init_example().returncode, 0)
        description = self.info()["page"]["preset"]["description"]
        empty = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, empty)
        done = self.reelforge("init", "--help", cwd=empty)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(f"educational: {description}", " ".join(done.stdout.split()))

    def test_a_post_type_without_a_model_takes_the_model_of_the_preset(self) -> None:
        done = self.reelforge(
            "init", "--language", "en", "--name", "X", "--post-type", "company",
            "--facts-command", "news=python3 news.py",
        )  # fmt: skip
        self.assertEqual(done.returncode, 0, done.stderr)
        written = tomllib.loads((self.root / "reelforge.toml").read_text())
        self.assertEqual(
            written["post_types"],
            {
                "company": {"model": "explainer"},
                "news": {"model": "explainer", "facts_command": "python3 news.py"},
            },
        )


class KnowledgeTableTest(unittest.TestCase):
    def load(self, knowledge: str) -> brand.Brand:
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            source = (EXAMPLES / "brand/brand.toml").read_text()
            head = source.split("[knowledge]")[0]
            (folder / "brand.toml").write_text(head + knowledge)
            return brand.load(folder, Path("/project"))

    def test_keys_resolve_from_the_project_root_and_unknown_keys_are_allowed(self) -> None:
        pack = self.load('[knowledge]\nswipe = "notes/swipe.md"\nmy_own = "/abs/file.md"\n')
        self.assertEqual(
            dict(pack.knowledge),
            {"swipe": Path("/project/notes/swipe.md"), "my_own": Path("/abs/file.md")},
        )

    def test_without_the_table_there_is_no_knowledge(self) -> None:
        self.assertEqual(dict(self.load("").knowledge), {})

    def test_a_wrong_entry_names_itself(self) -> None:
        for knowledge, reason in (
            ("[knowledge]\nlessons = 3\n", "knowledge.lessons is a file or folder"),
            ('[knowledge]\nlessons = ""\n', "knowledge.lessons is a file or folder"),
            ('[[knowledge]]\nlessons = "lessons.md"\n', "knowledge is a table"),
            ('[knowledge]\n"Bad Key" = "x.md"\n', "knowledge.Bad Key is not a key"),
        ):
            with self.subTest(knowledge=knowledge), self.assertRaises(BrandError) as error:
                self.load(knowledge)
            self.assertIn(reason, str(error.exception))


class ExampleSourceTest(unittest.TestCase):
    def run_source(self, *argv: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(EXAMPLES / "facts/from_file.py"), *argv],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_it_prints_the_facts_of_the_post(self) -> None:
        done = self.run_source(str(EXAMPLES / "facts/facts.json"), POST)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["name"], "Compound interest")

    def test_an_unknown_post_stops_with_the_known_ones(self) -> None:
        done = self.run_source(str(EXAMPLES / "facts/facts.json"), "nothing")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn(
            "no facts for «nothing» (it has: compound-interest, week-in-review)", done.stderr
        )
