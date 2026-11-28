"""The public API names the Renderer, not HyperFrames: the Renderer-neutral names work, and the
old HyperFrames names still work for one minor version, with a DeprecationWarning that names the
replacement."""

import unittest
import warnings
from pathlib import Path
from typing import ClassVar
from unittest import mock

from reelforge import api, cli_extension, hyperframes, renderer


class Checked(hyperframes.HyperFrames):
    """HyperFrames that records the projects it checks instead of running its check."""

    checked: ClassVar[list[tuple[Path, str]]] = []

    def check(self, project: Path, label: str) -> None:
        Checked.checked.append((project, label))


class CliAliasTest(unittest.TestCase):
    def test_cli_aliases_warn_at_the_caller_on_access_and_both_import_forms(self) -> None:
        helpers = ("ready", "options", "run", "checked")
        statements = (
            "; ".join(f"{name} = api.{name}" for name in helpers),
            f"from reelforge.api import {', '.join(helpers)}",
            "from reelforge.api import *",
        )
        for statement in statements:
            with self.subTest(statement=statement):
                names = {"api": api}
                with warnings.catch_warnings(record=True) as recorded:
                    warnings.simplefilter("always", DeprecationWarning)
                    exec(compile(statement, __file__, "exec"), names)  # noqa: S102
                alias_warnings = [
                    alert for alert in recorded if "check_hyperframes" not in str(alert.message)
                ]
                self.assertEqual(
                    {str(alert.message) for alert in alias_warnings},
                    {
                        f"reelforge.api.{name} is deprecated and will be removed in 0.4.0: "
                        f"use reelforge.cli_extension.{name}"
                        for name in helpers
                    },
                )
                for alert in alias_warnings:
                    self.assertIs(alert.category, DeprecationWarning)
                    self.assertEqual((alert.filename, alert.lineno), (__file__, 1))
                for name in helpers:
                    self.assertIs(names[name], getattr(cli_extension, name))


class RendererNamesTest(unittest.TestCase):
    def setUp(self) -> None:
        Checked.checked = []
        patch = mock.patch.dict(renderer.ADAPTERS, {"hyperframes": Checked})
        patch.start()
        self.addCleanup(patch.stop)

    def test_check_render_checks_the_project_with_the_renderer(self) -> None:
        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            api.check_render(Path("reel"), "post/reel")
        self.assertEqual(Checked.checked, [(Path("reel"), "post/reel")])
        self.assertIn("check_render", api.__all__)

    def test_check_hyperframes_still_checks_and_warns_with_its_replacement(self) -> None:
        with self.assertWarns(DeprecationWarning) as warned:
            old = api.check_hyperframes
        old(Path("reel"), "post/reel")
        self.assertEqual(Checked.checked, [(Path("reel"), "post/reel")])
        self.assertEqual(
            str(warned.warning),
            "reelforge.api.check_hyperframes is deprecated and will be removed in 0.4.0: "
            "use reelforge.api.check_render",
        )
        self.assertEqual(Path(warned.filename).name, Path(__file__).name)

    def test_importing_the_old_name_warns_too(self) -> None:
        with self.assertWarns(DeprecationWarning) as warned:
            from reelforge.api import check_hyperframes  # noqa: F401, PLC0415
        self.assertIn("reelforge.api.check_render", str(warned.warning))

    def test_a_star_import_still_gets_the_old_name_with_its_warning(self) -> None:
        names: dict = {}
        with self.assertWarns(DeprecationWarning) as warned:
            exec("from reelforge.api import *", names)  # noqa: S102
        self.assertIs(names["check_hyperframes"], api.check_render)
        self.assertIn("reelforge.api.check_render", str(warned.warning))

    def test_an_unknown_name_is_still_an_attribute_error(self) -> None:
        with self.assertRaises(AttributeError):
            api.check_anything  # noqa: B018

    def test_the_api_docstring_names_hyperframes_only_as_a_renderer(self) -> None:
        lines = [line for line in (api.__doc__ or "").splitlines() if "HyperFrames" in line]
        self.assertEqual([line for line in lines if "Renderer" not in line], [])


if __name__ == "__main__":
    unittest.main()
