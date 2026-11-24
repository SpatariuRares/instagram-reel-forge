"""The Claude Code plugin (#413): its manifest, its marketplace entry and its hooks are valid JSON
with the fields Claude Code reads, and the plugin has the same version as the package, since they
are released together with one tag. `claude plugin validate .` is the full check, by hand."""

import json
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "instagram-reel-forge"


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
