"""The Renderer of the project, `providers.renderer` of reelforge.toml, through its adapter in
ADAPTERS: `hyperframes` (the default and, for now, the only one). The Engine hands it the Scene
Plans of a post (compose.py) and gets back its files: the projects of its formats, the reel as
MP4, and the carousel slides and standalone image as JPEG. How a Scene Plan becomes a page, a
check, a video or an image is the Renderer's; the level and motion checks on the finished MP4
stay in the Engine (reel_checks.py)."""

from pathlib import Path
from typing import ClassVar, Protocol

from reelforge.blocks import Block

from . import config
from .compose import CarouselPlan, ImagePlan, ReelPlan
from .hyperframes import HyperFrames
from .reel_checks import ReelFacts


class Renderer(Protocol):
    """A Renderer: its name, the one of `providers.renderer`, its `schema`, the dataclass of its
    settings in [renderer.<name>] (None without), and what it does with the Scene
    Plans of a post. Each project is a folder the Engine has made and left to the Renderer. A
    plan points to the absolute source files of what the project shows (the sounds, the music
    and the Voiceover of a reel, and in its `sources` the presenter poses, the illustrations and
    the cover art): the Renderer stages them in its own layout."""

    name: ClassVar[str]
    schema: ClassVar[type | None]

    def carousel(self, project: Path, post: dict, plan: CarouselPlan) -> None:
        """Writes the project of the carousel of the composed `post` from its Scene Plan."""

    def image(self, project: Path, post: dict, plan: ImagePlan) -> None:
        """Writes the project of the standalone image from its Scene Plan."""

    def reel(self, project: Path, post: dict, plan: ReelPlan) -> None:
        """Writes the project of the reel of the composed `post` from its Scene Plan."""

    def check(self, project: Path, label: str) -> None:
        """Stops, with lines starting with `label`, if the project does not render cleanly."""

    def video(self, project: Path, target: Path) -> None:
        """The reel of the project as MP4, in `target`."""

    def slides(self, project: Path, plan: CarouselPlan) -> list[Path]:
        """The slides of the carousel as JPEG images, one per slide of the plan, in its order."""

    def snapshot(self, project: Path, plan: ImagePlan) -> Path:
        """The standalone image as one JPEG, captured from its Scene Plan."""

    def audio(self, project: Path) -> ReelFacts:
        """The music track the project holds (None without) and whether it holds a Voiceover:
        the audio facts of a reel made without a Scene Plan (render.render_reel)."""

    def block_problem(self, block: Block) -> str | None:
        """What a brand pack block must change for this Renderer, in one line; None if nothing.
        The Engine asks it of every brand pack block before any command (blocks.catalog_of)."""


# The registry of the Renderers (registry.py): the adapter of each, by its name in
# `providers.renderer`, the default first.
ADAPTERS: dict[str, type[Renderer]] = {HyperFrames.name: HyperFrames}


def current() -> Renderer:
    """The Renderer of the project."""
    return ADAPTERS[config.project().providers["renderer"]]()
