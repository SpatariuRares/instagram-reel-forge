"""The Claude Code plugin (#413): its manifest, its marketplace entry and its hooks are valid JSON
with the fields Claude Code reads, and the plugin has the same version as the package, since they
are released together with one tag. `claude plugin validate .` is the full check, by hand."""

import json
import re
import tomllib
import unittest
from pathlib import Path

from reelforge.brand import KNOWLEDGE

ROOT = Path(__file__).resolve().parent.parent
NAME = "instagram-reel-forge"
# The skills and agents of the plugin, by the name the others call them with.
SKILLS = (
    "prepare-post",
    "post-writer",
    "copywriter",
    "substance",
    "reel-critic",
    "director",
    "images",
    "find-meme",
    "voice",
    "viral",
    "init",
)


def read(path: str) -> dict:
    return json.loads((ROOT / path).read_text())


class ManifestTest(unittest.TestCase):
    def test_the_manifest_names_the_plugin_at_the_package_version(self) -> None:
        manifest = read(".claude-plugin/plugin.json")
        package = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
        self.assertEqual(manifest["name"], NAME)
        self.assertEqual(manifest["version"], package["version"])
        tagline = "Reels first, also carousels and single-image posts"
        self.assertTrue(manifest["description"].startswith(tagline))
        self.assertTrue(manifest["author"]["name"])

    def test_the_repository_is_its_own_marketplace(self) -> None:
        marketplace = read(".claude-plugin/marketplace.json")
        self.assertEqual(marketplace["name"], NAME)
        self.assertTrue(marketplace["owner"]["name"])
        self.assertEqual(
            [(entry["name"], entry["source"]) for entry in marketplace["plugins"]], [(NAME, "./")]
        )

    def test_the_hook_checks_posts_after_writes_and_edits(self) -> None:
        hooks = read("hooks/hooks.json")["hooks"]
        [entry] = hooks["PostToolUse"]
        self.assertLessEqual({"Write", "Edit"}, set(entry["matcher"].split("|")))
        [command] = entry["hooks"]
        self.assertEqual(command["type"], "command")
        self.assertEqual(command["command"], '"${CLAUDE_PLUGIN_ROOT}"/hooks/check-post.sh')
        self.assertTrue((ROOT / "hooks" / "check-post.sh").is_file())

    def test_skills_and_agents_have_their_folders(self) -> None:
        for folder in ("skills", "agents"):
            with self.subTest(folder=folder):
                self.assertTrue((ROOT / folder).is_dir())

    def test_the_init_skill_asks_and_calls_init(self) -> None:
        skill = (ROOT / "skills" / "init" / "SKILL.md").read_text()
        front, _, body = skill.removeprefix("---\n").partition("\n---\n")
        fields = dict(line.split(": ", 1) for line in front.splitlines())
        self.assertEqual(fields["name"], "init")
        self.assertTrue(fields["description"])
        self.assertIn("one question at a time", body)
        self.assertIn("reelforge init --answers", body)

    def test_the_init_skill_says_when_a_project_needs_python_path(self) -> None:
        skill = (ROOT / "skills" / "init" / "SKILL.md").read_text()
        self.assertIn("python_path", skill)
        self.assertIn("[cover] art", skill)
        self.assertIn("[texts] rules", skill)


def source(name: str) -> str:
    """The text of a skill (its SKILL.md and the files next to it) or of an agent."""
    agent = ROOT / "agents" / f"{name}.md"
    if agent.is_file():
        return agent.read_text()
    folder = ROOT / "skills" / name
    return "".join(
        path.read_text() for path in sorted(folder.rglob("*")) if path.suffix in {".md", ".py"}
    )


class KnowledgeKeysTest(unittest.TestCase):
    """The knowledge keys of the skills are the known keys of the engine, listed in the README
    with the skills that read them and in the init skill as optional keys."""

    def readme_table(self) -> dict[str, list[str]]:
        section = (ROOT / "README.md").read_text().split("## For skills", 1)[1]
        rows = re.findall(r"^\| `([a-z_]+)` \|[^|]*\| (.+) \|$", section, re.MULTILINE)
        return {key: re.findall(r"`([a-z-]+)`", readers) for key, readers in rows}

    def test_every_skill_and_agent_exists(self) -> None:
        for name in SKILLS:
            with self.subTest(name=name):
                self.assertTrue(source(name))

    def test_the_readme_lists_the_known_keys(self) -> None:
        self.assertEqual(list(self.readme_table()), list(KNOWLEDGE))

    def test_every_reader_in_the_readme_names_the_key(self) -> None:
        for key, readers in self.readme_table().items():
            self.assertTrue(readers, key)
            for reader in readers:
                with self.subTest(key=key, reader=reader):
                    self.assertIn(reader, SKILLS)
                    self.assertRegex(source(reader), rf"`(knowledge\.)?{key}`")

    def test_the_init_skill_lists_every_key(self) -> None:
        skill = (ROOT / "skills" / "init" / "SKILL.md").read_text()
        for key in KNOWLEDGE:
            with self.subTest(key=key):
                self.assertIn(f"`{key}`", skill)
