"""The poses of the brand pack's presenter, all from the same outfit, as a project stages
them; and the roles of the block fragments."""

import tempfile
import unittest
from pathlib import Path

from reelforge import hyperframes, presenter
from reelforge.brand import Presenter
from reelforge.compose import Sources


def in_folder(folder: Path) -> Presenter:
    """A presenter with a few poses, in the folder `folder`."""
    return Presenter(folder, "base", ("ciao", "festeggia"), (), {"greet": "ciao"})


def dress(project: Path, brand_presenter: Presenter, outfit: str, poses: tuple) -> None:
    """The poses of `outfit` staged in the HyperFrames project, as a plan carries them."""
    wardrobe = presenter.wardrobe(brand_presenter, outfit, poses)
    hyperframes.staged_sources(project, {}, Sources(presenter=wardrobe))


class DressTest(unittest.TestCase):
    def test_an_outfit_without_a_pose_stops_the_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outfits, project = Path(tmp) / "presentatrice", Path(tmp) / "progetto"
            (outfits / "formale").mkdir(parents=True)
            (outfits / "formale/ciao.png").write_bytes(b"")
            with self.assertRaises(SystemExit) as stop:
                dress(project, in_folder(outfits), "formale", ("ciao", "festeggia"))
        self.assertIn("without the poses festeggia", str(stop.exception.code))

    def test_the_poses_come_from_the_chosen_outfit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outfits, project = Path(tmp) / "presentatrice", Path(tmp) / "progetto"
            for outfit in ("base", "formale"):
                (outfits / outfit).mkdir(parents=True)
                (outfits / outfit / "ciao.png").write_text(outfit)
            (project / "assets/presenter").mkdir(parents=True)
            (project / "assets/presenter/ciao.png").write_text("base")
            dress(project, in_folder(outfits), "formale", ("ciao",))
            self.assertEqual((project / "assets/presenter/ciao.png").read_text(), "formale")

    def test_mouth_sheets_and_fit_files_stay_in_the_outfit_and_the_patches_are_copied(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outfits, project = Path(tmp) / "presentatrice", Path(tmp) / "progetto"
            base = outfits / "base"
            (base / "mouths/ciao").mkdir(parents=True)
            for name in ("ciao.png", "foglio.png", "mouth-sheet-ciao.png", "mouth-fit-ciao.json"):
                (base / name).write_text(name)
            (base / "mouths/ciao/open.png").write_text("open")
            dress(project, in_folder(outfits), "base", ("ciao",))
            copied = sorted(
                str(path.relative_to(project / "assets/presenter"))
                for path in (project / "assets/presenter").rglob("*.*")
            )
        self.assertEqual(copied, ["ciao.png", "mouths/ciao/open.png"])


class StagedTest(unittest.TestCase):
    PART = (
        '<div class="end">\n'
        '  <img class="presenter" src="assets/presenter/greet.png" alt="">\n'
        '  <div id="p" class="presenter"><img src="assets/presenter/greet.png" alt=""></div>\n'
        "</div>\n"
    )

    def test_the_role_of_a_block_becomes_the_pose_of_the_brand_pack(self) -> None:
        staged = hyperframes.staged(self.PART, in_folder(Path("/")))
        self.assertEqual(staged.count("assets/presenter/ciao.png"), 2)
        self.assertNotIn("greet", staged)

    def test_without_a_presenter_the_elements_that_show_her_go(self) -> None:
        self.assertEqual(hyperframes.staged(self.PART, None), '<div class="end">\n</div>\n')

    def test_a_role_the_brand_pack_does_not_give_stops_with_its_name(self) -> None:
        part = self.PART.replace("greet", "celebrate")
        with self.assertRaises(SystemExit) as stop:
            hyperframes.staged(part, in_folder(Path("/")))
        self.assertIn("«celebrate»", str(stop.exception.code))


if __name__ == "__main__":
    unittest.main()
