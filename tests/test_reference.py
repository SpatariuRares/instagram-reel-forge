"""The reference of the Renderer projects of the examples: one example post per model, with
every block (the engine's explainer, reelforge/examples/, and the profile post of the test brand
pack, tests/fixture/brand/esempi/), regenerated in its formats and compared with the versioned copy
in tests/riferimento/hyperframes/, the folder of the Renderer (`folders.reference` of the root
reelforge.toml). No MP4, no network, no real HyperFrames.

Before the comparison only what changes without meaning is removed (reelforge/reference.py): the
brand pack fonts, which in a real project may live outside the repo, come in as placeholders with
the same name; the reel music, which depends on tracks downloaded by hand and on ffmpeg, stays out
(the duration is already in index.html); binary files (images, sounds, fonts) are compared by size
and SHA-256, in a single list. The projects hold no dates, absolute paths or varying orders:
meta.json has a fixed date, copied from the format.
"""

import contextlib
import io
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from reelforge import brand, cli, models, paths, reference, render, renderer
from reelforge.blocks import Block
from reelforge.config import project


class ReferenceTest(unittest.TestCase):
    def test_the_reference_is_kept_in_the_folder_of_the_renderer(self) -> None:
        folder = reference.folder()
        self.assertEqual(folder.name, renderer.current().name)
        for model in ("scheda", "spiegazione"):
            projects = {path.name for path in (folder / model).iterdir()}
            self.assertEqual(projects, {"carousel", "reel", "image"})
            for format in projects:
                self.assertTrue((folder / model / format / "index.html").is_file())
        self.assertTrue((folder / reference.BINARIES).is_file())

    def test_the_preview_projects_match_the_reference(self) -> None:
        differences = reference.differences()
        if differences:
            self.fail(
                "the preview projects no longer match the reference\n\n"
                + "\n".join(differences)
                + "\nIf the difference is intended: uv run reelforge reference"
            )

    def test_a_changed_fixed_text_of_a_block_fails_with_its_file_and_lines(self) -> None:
        original = Block.part

        def changed(block: Block, renderer: str, format: str, suffix: str) -> str:
            """The closing fragment with one extra word in its last fixed text."""
            source = original(block, renderer, format, suffix)
            if block.name != "chiusura" or suffix != "html":
                return source
            head, _, tail = source.rpartition("</span>")
            return f"{head} CAMBIATO</span>{tail}"

        # Against a freshly written reference, so only the change below counts.
        with tempfile.TemporaryDirectory() as folder:
            target = reference.write(Path(folder) / "riferimento")
            with mock.patch.object(Block, "part", changed):
                differences = reference.differences(target)
        diff = "\n".join(differences)
        # The closing is in both formats of the explainer (the profile post has none).
        for format in ("carousel", "reel"):
            self.assertIn(f"--- reference/spiegazione/{format}/index.html", diff)
            self.assertIn(f"+++ projects/spiegazione/{format}/index.html", diff)
        self.assertRegex(diff, r"@@ -\d+(,\d+)? \+\d+(,\d+)? @@")
        self.assertRegex(diff, r"(?m)^-\s+<span [^>]*>[^<]*</span>$")
        self.assertRegex(diff, r"(?m)^\+\s+<span [^>]*>[^<]* CAMBIATO</span>$")
        self.assertEqual(len(differences), 2)

    def test_the_update_command_rewrites_the_reference_and_then_it_matches(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "riferimento"
            # A file the projects no longer have: the update removes it.
            (target / "vecchio").mkdir(parents=True)
            (target / "vecchio/index.html").write_text("<p>prima</p>\n")
            with (
                mock.patch.object(cli, "write_reference", lambda: reference.write(target)),
                contextlib.redirect_stdout(io.StringIO()) as shown,
            ):
                cli.main(["reference"])
            self.assertEqual(shown.getvalue(), f"{target}\n")
            self.assertFalse((target / "vecchio").exists())
            self.assertTrue((target / "scheda/reel/index.html").is_file())
            self.assertIn("assets/presenter/ciao.png", (target / reference.BINARIES).read_text())
            self.assertEqual(reference.differences(target), [])

    def test_without_a_reference_folder_the_command_says_it_is_missing(self) -> None:
        with (
            mock.patch.object(paths, "project", lambda: replace(project(), reference=None)),
            self.assertRaises(SystemExit) as stop,
        ):
            cli.main(["riferimento"])  # the old name still works as an alias
        self.assertIn("folders.reference", str(stop.exception.code))


class ExamplesTest(unittest.TestCase):
    """The example of each model: the brand pack ones from its folder, the rest from the engine."""

    def test_each_model_takes_its_example_from_where_it_is(self) -> None:
        folders = {model.name: render.examples_of(model) for model in models.all_models()}
        self.assertEqual(
            folders, {"scheda": brand.current().examples, "spiegazione": paths.PREVIEW}
        )

    def test_without_examples_in_the_brand_pack_the_engine_ones_are_used(self) -> None:
        pack = replace(brand.current(), examples=None)
        with mock.patch.object(brand, "current", lambda: pack):
            self.assertEqual(render.examples_of(models.SPIEGAZIONE), paths.PREVIEW)


if __name__ == "__main__":
    unittest.main()
