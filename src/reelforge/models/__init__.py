"""The models: how a post becomes a sequence of blocks of the catalog (reelforge/blocks/ and the
brand pack blocks), in the carousel and in the reel. A model picks the blocks and their options
(the background, the side of the presenter) and composes the post from texts and facts: how the
blocks are made is up to the blocks.

Where things live:

- model.py: the Model contract, and the helpers the engine models share (`explained`, the slides
  of an explainer, and `closing`, the closing block of the brand pack).
- one module per engine model, each with its `FORMAT` (the `format` of copy.json that picks it)
  and its `MODEL`: explainer.py («explainer»), meme.py («meme»), promo.py («promo»),
  news_recap.py («news-recap»).
- this package: ENGINE, the registry of the engine models by `format`, the only place a `format`
  picks a model, and the brand pack models, one per file with `MODEL` in the `[models]` folder of
  brand.toml.

A new engine model is a new module here with `FORMAT` and `MODEL`, reusing the shared helpers of
model.py rather than copying them, and one entry in ENGINE; its compose rules go in content.py.
Its name is then reserved: a brand pack model cannot take it.

A post without `format` uses the default model of the brand pack or, without one, the model of
the Page Type Preset (model_of)."""

import importlib.util
import re
import sys
import zlib
from functools import cache
from pathlib import Path

from .. import brand, config
from . import explainer, meme, news_recap, promo
from .meme import meme_image, meme_slides
from .model import COVER_THEME, POINT, POINT_THEMES, SIDES, Model, closing, explained
from .news_recap import news_slide
from .promo import promoted

# The `format` of copy.json that picks each engine model (ENGINE).
EXPLAINER = explainer.FORMAT
MEME_FORMAT = meme.FORMAT
PROMO_FORMAT = promo.FORMAT
NEWS_RECAP_FORMAT = news_recap.FORMAT
# The parts of a promotional post in copy.json, in their order: each one a slide.
PROMO_PARTS = promo.PARTS
EXPLAINER_MODEL = explainer.MODEL
MEME = meme.MODEL
PROMO = promo.MODEL
NEWS_RECAP = news_recap.MODEL
# The engine models, by the `format` of copy.json that picks them: their names are reserved.
ENGINE = {module.FORMAT: module.MODEL for module in (explainer, meme, promo, news_recap)}

__all__ = [
    "COVER_THEME",
    "ENGINE",
    "EXPLAINER",
    "EXPLAINER_MODEL",
    "MEME",
    "MEME_FORMAT",
    "NEWS_RECAP",
    "NEWS_RECAP_FORMAT",
    "POINT",
    "POINT_THEMES",
    "PROMO",
    "PROMO_FORMAT",
    "PROMO_PARTS",
    "SIDES",
    "Model",
    "all_models",
    "closing",
    "explained",
    "meme_image",
    "meme_slides",
    "model_of",
    "news_slide",
    "promoted",
]

# The fields a brand pack model of before the Renderer boundary may still pass, with what to do
# instead: they were the HyperFrames tracks of the music and of the cuts.
REMOVED = {
    "music_track": "drop it, and write music_after_cuts=True if the music was on a track above"
    " that of the cuts (the explainer's 4)",
    "cut_track": "drop it, the Renderer places the cuts' whooshes",
}
UNEXPECTED = re.compile(r"Model\.__init__\(\) got an unexpected keyword argument '(\w+)'")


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
    """The models of the project: those of the brand pack, then the explainer. «meme», «promo»
    and «news-recap» have no example post in reelforge/examples/ yet, so the preview and the
    reference leave them out; the first scene of «promo» and «news-recap» is the explainer's
    cover."""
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
