"""The explainer model (`"format": "explainer"`): a cover, one slide per item of `slides`, the
closing block. Carousel and reel are the same sequence."""

from pathlib import Path

from .model import POINT, Model, explained

FORMAT = "explainer"


def _compose(cf: str, folder: Path, copy: dict) -> dict:
    # The explainer rules read the models package: imported only when needed.
    from ..content import explainer

    return explainer(cf, folder, copy)


MODEL = Model(
    name=FORMAT,
    carousel=explained,
    reel=explained,
    compose=_compose,
    kinds=(POINT, "image"),
    music_after_cuts=True,
)
