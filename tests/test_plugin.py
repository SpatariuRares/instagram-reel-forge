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
    "analyze",
    "init",
    "init-presenter",
    "to-briefs",
    "plan-posts",
)


def read(path: str) -> dict:
    return json.loads((ROOT / path).read_text())


def skill_file(name: str) -> tuple[dict[str, str], str]:
    """The frontmatter fields and the body of `skills/<name>/SKILL.md`, split at its `---` lines."""
    text = (ROOT / "skills" / name / "SKILL.md").read_text()
    front, sep, body = text.removeprefix("---\n").partition("\n---\n")
    if not sep:
        raise AssertionError(f"skills/{name}/SKILL.md has no closing --- line")
    return dict(line.split(": ", 1) for line in front.splitlines()), body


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
        fields, body = skill_file("init")
        self.assertEqual(fields["name"], "init")
        self.assertTrue(fields["description"])
        self.assertIn("one question at a time", body)
        self.assertIn("reelforge init --answers", body)

    def test_the_init_skill_says_when_a_project_needs_python_path(self) -> None:
        skill = (ROOT / "skills" / "init" / "SKILL.md").read_text()
        self.assertIn("python_path", skill)
        self.assertIn("[cover] art", skill)
        self.assertIn("[texts] rules", skill)


class PreparePostTest(unittest.TestCase):
    def test_prepare_post_only_waits_for_a_reel_length_when_rendering_a_reel(self) -> None:
        skill = (ROOT / "skills" / "prepare-post" / "SKILL.md").read_text()
        length = skill.split("## 1. Length", 1)[1].split("## 2.", 1)[0]
        self.assertRegex(length, r"(?s)If `page\.formats` includes `reel`.*ask.*wait")
        self.assertRegex(length, r"(?s)omits `reel`\),\s+skip the question")
        self.assertIn("a post without a reel has no `reel_seconds`", length)

    def test_prepare_post_documents_full_render_and_single_image_redo(self) -> None:
        skill = (ROOT / "skills" / "prepare-post" / "SKILL.md").read_text()
        self.assertIn('argument-hint: "<post id> [post type] [reel|carousel|image|caption]"', skill)
        full_render = skill.split("## 6. Blocks and render", 1)[1].split("## 7.", 1)[0]
        for term in (
            "`reelforge render <id>`",
            "`page.formats`",
            "`image.jpg`",
            "`handoff.json`",
        ):
            self.assertIn(term, full_render)
        redo = skill.split("## 9. One piece only", 1)[1]
        self.assertIn("`reelforge render <id> reel|carousel|image|caption`", redo)
        self.assertIn("`handoff.json`", redo)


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


class BatchFlowTest(unittest.TestCase):
    """The batch flow (#85): `plan-posts` writes one Batch plan, `to-briefs` turns it into Post
    briefs and lists their frontier, `prepare-post` makes each post (#86-#88)."""

    def skill(self, name: str) -> tuple[dict[str, str], str]:
        return skill_file(name)

    def test_valid_frontmatter(self) -> None:
        fields, _ = self.skill("plan-posts")
        self.assertEqual(fields["name"], "plan-posts")
        self.assertTrue(fields["description"])
        self.assertTrue(fields["argument-hint"])

    def test_plan_posts_starts_like_prepare_post_and_writes_the_three_sections(self) -> None:
        _, body = self.skill("plan-posts")
        for term in (
            "reelforge info --json",
            "show its one line and stop",
            "`plans/`",
            "## Chosen",
            "## Shared resources",
            "## Discarded",
            "Write no brief",
        ):
            with self.subTest(term=term):
                self.assertIn(term, body)

    def test_to_briefs_reads_a_batch_plan_and_points_back_to_it(self) -> None:
        _, body = self.skill("to-briefs")
        self.assertIn("Batch plan", body)
        self.assertRegex(body, r'plan = "plans/')

    def test_to_briefs_runs_the_frontier_on_a_plan_and_marks_a_resource_done(self) -> None:
        _, body = self.skill("to-briefs")
        self.assertIn("frontier.py <renders/plans/<date>.md>", body)
        self.assertIn("scripts/brief_status.py <renders>/<id>/brief.md done", body)

    def test_plan_posts_speaks_of_batches_not_of_the_calendar(self) -> None:
        fields, body = self.skill("plan-posts")
        for text in (fields["description"], body):
            for word in ("the week", "today", "last week"):
                with self.subTest(word=word):
                    self.assertNotIn(word, text.replace("today's date", ""))

    def test_the_readme_and_glossary_name_the_batch_flow(self) -> None:
        readme = (ROOT / "README.md").read_text()
        for name in ("`plan-posts`", "`to-briefs`"):
            with self.subTest(name=name):
                self.assertIn(name, readme)
        self.assertIn("**Batch plan**:", (ROOT / "GLOSSARY.md").read_text())


class AnalyzeSkillTest(unittest.TestCase):
    """The analyze skill turns `forge-analytics report` output (the analytics package of
    socialForge, which replaced `reelforge report`) into `knowledge.lessons` (#50)."""

    def test_valid_frontmatter(self) -> None:
        fields, _ = skill_file("analyze")
        self.assertEqual(fields["name"], "analyze")
        self.assertTrue(fields["description"])
        self.assertTrue(fields["argument-hint"])

    def test_reads_project_context_from_reelforge_info(self) -> None:
        _, body = skill_file("analyze")
        self.assertIn("reelforge info --json", body)
        for field in (
            "page.language",
            "page.preset.metric",
            "knowledge.lessons",
            "folders.renders",
            "states",
        ):
            with self.subTest(field=field):
                self.assertIn(field, body)
        self.assertIn("[knowledge]", body)
        self.assertIn("brand.toml", body)
        self.assertRegex(body, r"stop and ask.*declare")

    def test_runs_forge_analytics_report_with_fallback_and_empty_guidance(self) -> None:
        fields, body = skill_file("analyze")
        self.assertNotIn("reelforge report", body)
        self.assertIn("forge-analytics report", fields["description"])
        self.assertIn("forge-analytics report <day> --json --content=", body)
        self.assertIn("--renders=", body)
        self.assertIn('"schema_version": 1', body)
        self.assertIn("insights.json", body)
        self.assertRegex(body, r"external publishing app")

    def test_cross_references_copy_and_critiques_and_compares_within_kind(self) -> None:
        _, body = skill_file("analyze")
        self.assertIn("copy.json", body)
        self.assertIn("critique/", body)
        self.assertRegex(body, r"top\s+3.*bottom\s+3|top\s+3.*and.*bottom\s+3")
        self.assertRegex(body, r"reels\s+against\s+reels")
        self.assertRegex(body, r"carousels\s+against\s+carousels\*\* \(`carousel`")
        self.assertRegex(body, r"images\s+against\s+images\*\* \(`image`\)")
        self.assertNotIn("(`post`", body)
        for metric in ("skip_pct", "avg_watch_s", "saved_pct", "shares_pct"):
            with self.subTest(metric=metric):
                self.assertIn(metric, body)
        for group in ("hook formula", "model", "slides", "outfit", "weekday", "hour"):
            with self.subTest(group=group):
                self.assertIn(group, body)

    def test_enforces_prudence_no_pii_and_no_auto_commit(self) -> None:
        _, body = skill_file("analyze")
        lower = body.lower()
        self.assertRegex(lower, r"<5|fewer than 5")
        self.assertIn("signal", lower)
        self.assertRegex(lower, r"outlier.*not\s+a\s+trend")
        self.assertRegex(lower, r"never\s+invent\s+causal")
        self.assertRegex(lower, r"aggregate\s+post\s+metrics")
        for pii in ("handles", "profiles", "comments"):
            with self.subTest(pii=pii):
                self.assertIn(pii, lower)
        self.assertRegex(lower, r"never\s+(auto-)?commit|do\s+not\s+commit")

    def test_defines_lessons_structure_and_prior_lesson_handling(self) -> None:
        _, body = skill_file("analyze")
        lower = body.lower()
        self.assertRegex(lower, r"(at\s+most\s+3|max(imum)?\s+3).*lessons")
        self.assertRegex(lower, r"(1|one)\s+concrete\s+experiment")
        self.assertRegex(lower, r"keep.*still\s+supports")
        self.assertRegex(lower, r"drop.*contradict")
        for header_part in ("date", "checkpoint day", "counts per kind"):
            with self.subTest(header_part=header_part):
                self.assertIn(header_part, lower)

    def test_contains_no_instagram_api_token_or_auxio_references(self) -> None:
        skill = (ROOT / "skills" / "analyze" / "SKILL.md").read_text()
        for forbidden in (
            "graph.instagram.com",
            "graph.facebook.com",
            "INSTAGRAM_ACCESS_TOKEN",
            "token.json",
            "auxio",
            "build.py",
            "lezioni.md",
            "da-pubblicare",
            "explainer",
            "startup",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden.lower(), skill.lower())
