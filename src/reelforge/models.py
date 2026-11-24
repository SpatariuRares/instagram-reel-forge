"""The models: how a post becomes a sequence of blocks of the catalog
(reelforge/blocks/ and the brand pack blocks), in the carousel and in the reel. The engine has the
explainer model (`"format": "explainer"` in copy.json), «spiegazione»; the others come with the
brand pack, one per file with `MODEL` in the `[models]` folder of brand.toml, and a post
without `format` uses its default model. A model picks the blocks and their options (the
background, the side of the presenter) and composes the post from texts and facts: how the blocks
are made is up to the blocks."""

import importlib.util
import sys
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from reelforge.blocks import CATALOG

from . import brand
from .texts import hook_text

EXPLAINER = "explainer"
# The block of a slide of an explainer that does not pick one (`kind`).
POINT = "punto"
# The backgrounds of the slides of an explainer, in turn, and the side of the presenter,
# alternating; the cover always on lime.
POINT_THEMES = ("chiaro", "nero", "tenue")
SIDES = ("destra", "sinistra")
COVER_THEME = "lime"


@dataclass(frozen=True)
class Model:
    name: str
    # The slides of the carousel and the scenes of the reel, from the composed post: each with
    # its block (`kind`) and its texts.
    carousel: Callable[[dict], list[dict]]
    reel: Callable[[dict], list[dict]]
    # The post composed from copy.json (`copy`) and the facts of the post folder: the name, the
    # folder and copy.json. Stops with the rules that do not hold.
    compose: Callable[[str, Path, dict], dict]
    # The blocks the slides of copy.json can pick, in the order of the messages.
    kinds: tuple[str, ...] = ()
    # The tracks of the music and of the whoosh of each cut: HyperFrames mixes the sounds in
    # page order, which the engine sets by track, and another order changes the audio.
    music_track: int = 3
    cut_track: Callable[[int], int] = lambda n: 3

    def reel_seconds(self, post: dict) -> float:
        """How long the reel lasts: the sum of its scenes."""
        return sum(CATALOG[scene["kind"]].seconds(scene, post) for scene in self.reel(post))

    def first_scene(self, copy: dict) -> float:
        """How long the first scene of the reel lasts, from copy.json even uncomposed: it asks its
        block, with the hook without emoji (empty, if copy.json has none)."""
        post = copy | {"hook_text": hook_text(copy.get("hook", ""))}
        scene = self.reel(post)[0]
        return CATALOG[scene["kind"]].seconds(scene, post)


def explained(post: dict) -> list[dict]:
    """The slides of an explainer: the cover, one per item of `slides` in copy.json (a point, if
    it does not pick another block), with the backgrounds in turn and the presenter right and left
    if the slide does not pick the side, and the closing block of the brand pack, if it has one. A
    first slide of a block that can open the post (an image) is the cover, on lime, in place of
    `copertina`."""
    slides = [{"kind": POINT, **slide} for slide in post.get("slides", [])]
    cover = {"kind": "copertina"}
    if slides and getattr(CATALOG.get(slides[0]["kind"]), "opens", False):
        cover = dict(slides.pop(0), cover=True, theme=COVER_THEME)
    middle = [
        {"side": SIDES[n % 2], **slide, "theme": POINT_THEMES[n % 3]}
        for n, slide in enumerate(slides)
    ]
    closing = brand.current().closing
    return [cover, *middle, *([{"kind": closing}] if closing else [])]


def _explainer(cf: str, folder: Path, copy: dict) -> dict:
    # The explainer rules read this module: imported only when needed.
    from .content import explainer

    return explainer(cf, folder, copy)


SPIEGAZIONE = Model(
    name="spiegazione",
    carousel=explained,
    reel=explained,
    compose=_explainer,
    kinds=(POINT, "immagine"),
    music_track=4,
)


@cache
def _pack_models(folder: Path) -> tuple[Model, ...]:
    """The models of the `folder` of a brand pack, one per file with `MODEL`, read once per
    process."""
    prefix = f"_brand_models_{zlib.crc32(str(folder).encode()):08x}"
    found = []
    for file in sorted(folder.glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"{prefix}.{file.stem}", file)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        if not isinstance(getattr(module, "MODEL", None), Model):
            raise brand.BrandError(f"{file}: a brand pack model has MODEL, a Model")
        if module.MODEL.name == SPIEGAZIONE.name:
            raise brand.BrandError(f"{file}: «{SPIEGAZIONE.name}» is already the engine model")
        found.append(module.MODEL)
    return tuple(found)


def all_models() -> tuple[Model, ...]:
    """The models of the project: those of the brand pack, then the explainer."""
    folder = brand.current().models
    return (*(_pack_models(folder) if folder else ()), SPIEGAZIONE)


def model_of(post: dict) -> Model:
    """The model of a post, from copy.json (even uncomposed): the explainer or the default model
    of the brand pack (`[models].default` of brand.toml)."""
    if post.get("format") == EXPLAINER:
        return SPIEGAZIONE
    default = brand.current().default_model
    for model in all_models():
        if model.name == default:
            return model
    sys.exit(
        f"the brand pack lacks the model of a post without «format» ([models].default of "
        f"brand.toml: «{default}»)"
    )
