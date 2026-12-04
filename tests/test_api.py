"""The public API names the Renderer, not HyperFrames: the Renderer-neutral names work, and the
old HyperFrames names still work for one minor version, with a DeprecationWarning that names the
replacement."""

import unittest
import warnings
from dataclasses import replace
from pathlib import Path
from typing import ClassVar
from unittest import mock

from reelforge import api, blocks, brand, hyperframes, presenter, renderer


class Checked(hyperframes.HyperFrames):
    """HyperFrames that records the projects it checks instead of running its check."""

    checked: ClassVar[list[tuple[Path, str]]] = []

    def check(self, project: Path, label: str) -> None:
        Checked.checked.append((project, label))


class CliAliasTest(unittest.TestCase):
    def test_removed_cli_aliases_are_unavailable_on_access_and_both_import_forms(self) -> None:
        helpers = ("ready", "options", "run", "checked")
        names: dict = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            exec("from reelforge.api import *", names)  # noqa: S102
            for name in helpers:
                with self.subTest(name=name, access="attribute"):
                    with self.assertRaises(AttributeError):
                        getattr(api, name)
                with self.subTest(name=name, access="explicit import"):
                    with self.assertRaises(ImportError):
                        exec(f"from reelforge.api import {name}", {})  # noqa: S102
                with self.subTest(name=name, access="wildcard import"):
                    self.assertNotIn(name, names)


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


class OldBrandPackNamesTest(unittest.TestCase):
    """The names brand pack blocks used before the Renderer took over the fonts and the image of
    the presenter: they still resolve for one minor version, with a DeprecationWarning."""

    def test_the_font_faces_still_resolve_with_a_warning(self) -> None:
        root = Path(__file__).resolve().parent.parent
        pack = brand.load(root / "tests/fixture/brand", root)
        self.assertTrue(pack.fonts)
        with self.assertWarns(DeprecationWarning) as warned:
            faces = pack.font_faces
        self.assertEqual(faces, hyperframes.font_faces(pack))
        self.assertIn("removed in 0.4.0", str(warned.warning))
        with self.assertWarns(DeprecationWarning):
            face = pack.fonts[0].face
        self.assertEqual(face, hyperframes.font_faces(replace(pack, fonts=pack.fonts[:1])))

    def test_the_image_of_the_presenter_still_resolves_with_a_warning(self) -> None:
        with self.assertWarns(DeprecationWarning) as warned:
            image = presenter.IMAGE
        self.assertIs(image, blocks.PRESENTER_IMAGE)
        self.assertIn("reelforge.blocks.PRESENTER_IMAGE", str(warned.warning))
