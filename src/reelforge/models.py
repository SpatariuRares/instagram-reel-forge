"""The models: how a post becomes a sequence of blocks of the catalog
(reelforge/blocks/ and the brand pack blocks), in the carousel and in the reel. The engine has
three models, each picked by the `format` of copy.json: the explainer model (`"format":
"explainer"`), «explainer», the meme model (`"format": "meme"`), «meme», and the promo model
(`"format": "promo"`), «promo». The others come with the brand pack, one per file with `MODEL` in
the `[models]` folder of brand.toml. A post without `format` uses the default model of the brand
pack or, without one, the model of the Page Type Preset (model_of). A model picks the blocks and
their options (the background, the side of the presenter) and composes the post from texts and
facts: how the blocks are made is up to the blocks."""

import importlib.util
import re
import sys
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from reelforge.blocks import CATALOG

from . import brand, config
from .texts import hook_text

# The `format` of copy.json that picks each engine model (ENGINE).
EXPLAINER = "explainer"
MEME_FORMAT = "meme"
PROMO_FORMAT = "promo"
# The parts of a promotional post in copy.json, in their order: each one a slide.
PROMO_PARTS = ("offer", "proof", "cta")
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
    # The slide of a standalone image. Without one, the first carousel slide is the image.
    image: Callable[[dict], dict] | None = None

    def image_slide(self, post: dict) -> dict:
        slide = (
            self.image(post) if self.image is not None else next(iter(self.carousel(post)), None)
        )
        if not slide:
            sys.exit(f"{self.name}: the model does not produce a slide for image")
        return slide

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


EXPLAINER_MODEL = Model(
    name="explainer",
    carousel=explained,
    reel=explained,
    compose=_explainer,
    kinds=(POINT, "immagine"),
    music_after_cuts=True,
)


def meme_image(post: dict) -> dict:
    """The slide of a meme: one image (`immagine`), the picture of copy.json with the setup on the
    line above it; the punchline is the hook, in the lettering of the picture."""
    return {"kind": "immagine", "image": post.get("image", ""), "title": post.get("setup", "")}


def meme_slides(post: dict) -> list[dict]:
    return [meme_image(post)]


def _meme(cf: str, folder: Path, copy: dict) -> dict:
    # The meme rules read this module: imported only when needed.
    from .content import meme

    return meme(cf, folder, copy)


def _meme_reel(post: dict) -> list[dict]:
    """The reel of a meme: the image, then the closing block of the brand pack, if it has one."""
    closing = brand.current().closing
    return [*meme_slides(post), *([{"kind": closing}] if closing else [])]


# The image post is the meme alone: the carousel is one slide, without the closing.
MEME = Model(
    name=MEME_FORMAT,
    carousel=meme_slides,
    reel=_meme_reel,
    compose=_meme,
    kinds=("immagine",),
    image=meme_image,
)


def promoted(post: dict) -> list[dict]:
    """The slides of a promotional post: those of an explainer (explained) whose slides are the
    offer, the proof and the call to action of copy.json, in that order; a part still missing
    from an uncomposed copy.json is left out."""
    return explained(post | {"slides": [post[part] for part in PROMO_PARTS if part in post]})


def _promo(cf: str, folder: Path, copy: dict) -> dict:
    # The rules of the promo model read this module: imported only when needed.
    from .content import promo

    return promo(cf, folder, copy)


PROMO = Model(
    name=PROMO_FORMAT,
    carousel=promoted,
    reel=promoted,
    compose=_promo,
    kinds=EXPLAINER_MODEL.kinds,
    music_after_cuts=True,
)
# The engine models, by the `format` of copy.json that picks them: their names are reserved.
ENGINE = {EXPLAINER: EXPLAINER_MODEL, MEME_FORMAT: MEME, PROMO_FORMAT: PROMO}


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
        if module.MODEL.name in {model.name for model in ENGINE.values()}:
            raise brand.BrandError(f"{file}: «{module.MODEL.name}» is already an engine model")
        found.append(module.MODEL)
    return tuple(found)


def all_models() -> tuple[Model, ...]:
    """The models of the project: those of the brand pack, then the explainer. «meme» and «promo»
    have no example post in reelforge/examples/ yet, so the preview and the reference leave them
    out; the first scene of «promo» is the explainer's cover."""
    folder = brand.current().models
    return (*(_pack_models(folder) if folder else ()), EXPLAINER_MODEL)


def model_of(post: dict) -> Model:
    """The model of a post, from copy.json (even uncomposed): the engine model of its `format`
    (ENGINE); without, the default model of the brand pack (`[models].default` of brand.toml) or,
    when it has none, the model of the Page Type Preset (`model`, which `[preset]` may override)."""
    if post.get("format") in ENGINE:
        return ENGINE[post["format"]]
    default = brand.current().default_model or config.project().preset.model
    if default in config.RENAMED_MODELS:
        sys.exit(
            f"the model of a post without «format»: {config.renamed_model(default)} in "
            "[models].default or [preset].model of brand.toml"
        )
    for model in (*all_models(), *ENGINE.values()):
        if model.name == default:
            return model
    sys.exit(
        f"the project lacks «{default}», the model of a post without «format» ([models].default "
        "of brand.toml, else the model of the Page Type Preset)"
    )
