"""The models: how a post becomes a sequence of blocks of the catalog
(reelforge/blocks/ and the brand pack blocks), in the carousel and in the reel. The engine has the
explainer model (`"format": "explainer"` in copy.json), «spiegazione», and the meme model
(`"format": "meme"`), «meme»; the others come with the brand pack, one per file with `MODEL` in
the `[models]` folder of brand.toml, and a post without `format` uses its default model. A model
picks the blocks and their options (the background, the side of the presenter) and composes the
post from texts and facts: how the blocks are made is up to the blocks."""

import importlib.util
import re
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
MEME_FORMAT = "meme"
# The block of a slide of an explainer that does not pick one (`kind`).
POINT = "punto"
# The backgrounds of the slides of an explainer, in turn, and the side of the presenter,
# alternating; the cover always on lime.
POINT_THEMES = ("chiaro", "nero", "tenue")
SIDES = ("destra", "sinistra")
COVER_THEME = "lime"
# The fields a brand pack model of before the Renderer boundary may still pass, with what to do
# instead: they were the HyperFrames tracks of the music and of the cuts.
REMOVED = {
    "music_track": "drop it, and write music_after_cuts=True if the music was on a track above"
    " that of the cuts (the explainer's 4)",
    "cut_track": "drop it, the Renderer places the cuts' whooshes",
}
UNEXPECTED = re.compile(r"Model\.__init__\(\) got an unexpected keyword argument '(\w+)'")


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
    # In the reel, the music mixes after the whooshes of the cuts instead of before them: the
    # sounds are mixed in order, and another order changes the audio.
    music_after_cuts: bool = False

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
    music_after_cuts=True,
)


def meme(post: dict) -> list[dict]:
    """The slide of a meme: one image (`immagine`), the picture of copy.json with the setup on the
    line above it; the punchline is the hook, in the lettering of the picture."""
    return [{"kind": "immagine", "image": post.get("image", ""), "title": post.get("setup", "")}]


def _meme(cf: str, folder: Path, copy: dict) -> dict:
    # The meme rules read this module: imported only when needed.
    from .content import meme

    return meme(cf, folder, copy)


def _meme_reel(post: dict) -> list[dict]:
    """The reel of a meme: the image, then the closing block of the brand pack, if it has one."""
    closing = brand.current().closing
    return [*meme(post), *([{"kind": closing}] if closing else [])]


# The image post is the meme alone: the carousel is one slide, without the closing.
MEME = Model(name="meme", carousel=meme, reel=_meme_reel, compose=_meme, kinds=("immagine",))
# The engine models: a brand pack model cannot take their names.
ENGINE_MODELS = (SPIEGAZIONE, MEME)


@cache
def _pack_models(folder: Path) -> tuple[Model, ...]:
    """The models of the `folder` of a brand pack, one per file with `MODEL`, read once per
    process. A model passing a field that is gone (REMOVED) stops with BrandError, in one line."""
    prefix = f"_brand_models_{zlib.crc32(str(folder).encode()):08x}"
    found = []
    for file in sorted(folder.glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"{prefix}.{file.stem}", file)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except TypeError as error:
            old = UNEXPECTED.search(str(error))
            if not old or old[1] not in REMOVED:
                raise
            raise brand.BrandError(
                f"{file}: Model({old[1]}=…) is the old style, {old[1]} is gone: {REMOVED[old[1]]}"
            ) from None
        if not isinstance(getattr(module, "MODEL", None), Model):
            raise brand.BrandError(f"{file}: a brand pack model has MODEL, a Model")
        if module.MODEL.name in (model.name for model in ENGINE_MODELS):
            raise brand.BrandError(f"{file}: «{module.MODEL.name}» is already the engine model")
        found.append(module.MODEL)
    return tuple(found)


def all_models() -> tuple[Model, ...]:
    """The models of the project: those of the brand pack, then the explainer. The meme is not
    among them yet: it has no example post in reelforge/examples/ for the preview."""
    folder = brand.current().models
    return (*(_pack_models(folder) if folder else ()), SPIEGAZIONE)


def model_of(post: dict) -> Model:
    """The model of a post, from copy.json (even uncomposed): the explainer, the meme or the
    default model of the brand pack (`[models].default` of brand.toml)."""
    if post.get("format") == EXPLAINER:
        return SPIEGAZIONE
    if post.get("format") == MEME_FORMAT:
        return MEME
    default = brand.current().default_model
    for model in all_models():
        if model.name == default:
            return model
    sys.exit(
        f"the brand pack lacks the model of a post without «format» ([models].default of "
        f"brand.toml: «{default}»)"
    )
