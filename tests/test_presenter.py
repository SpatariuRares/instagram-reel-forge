"""Le pose della presentatrice, tutte dallo stesso outfit."""

import tempfile
import unittest
from pathlib import Path

from auxio_social import presenter


class DressTest(unittest.TestCase):
    def test_an_outfit_without_a_pose_stops_the_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outfits, project = Path(tmp) / "presentatrice", Path(tmp) / "progetto"
            (outfits / "formale").mkdir(parents=True)
            (outfits / "formale/ciao.png").write_bytes(b"")
            original, presenter.PRESENTER = presenter.PRESENTER, outfits
            try:
                with self.assertRaises(SystemExit) as stop:
                    presenter.dress(project, "formale", ("ciao", "festeggia"))
            finally:
                presenter.PRESENTER = original
        self.assertIn("senza le pose festeggia", str(stop.exception.code))

    def test_the_poses_come_from_the_chosen_outfit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outfits, project = Path(tmp) / "presentatrice", Path(tmp) / "progetto"
            for outfit in ("base", "formale"):
                (outfits / outfit).mkdir(parents=True)
                (outfits / outfit / "ciao.png").write_text(outfit)
            (project / "assets/presenter").mkdir(parents=True)
            (project / "assets/presenter/ciao.png").write_text("base")
            original, presenter.PRESENTER = presenter.PRESENTER, outfits
            try:
                presenter.dress(project, "formale", ("ciao",))
            finally:
                presenter.PRESENTER = original
            self.assertEqual((project / "assets/presenter/ciao.png").read_text(), "formale")


if __name__ == "__main__":
    unittest.main()
