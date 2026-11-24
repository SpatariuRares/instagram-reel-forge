"""I modelli (README, «I modelli»): come un post diventa una sequenza di blocchi del catalogo
(reelforge/blocks/ e i blocchi del brand pack), nel carosello e nel reel. Il motore ha il modello
della spiegazione (`"format": "explainer"` in copy.json), «spiegazione»; gli altri li porta il
brand pack, uno per file con `MODEL` nella cartella di `[models]` di brand.toml (#407), e un post
senza `format` usa il suo modello di default. Un modello sceglie i blocchi e le loro opzioni (il
fondo, il lato della presentatrice) e compone il post dai testi e dai fatti: come sono fatti i
blocchi lo dicono i blocchi."""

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
# Il blocco di una slide di una spiegazione che non ne sceglie uno (`kind`).
POINT = "punto"
# I fondi delle slide di una spiegazione, a turno, e il lato della presentatrice, alterno; la
# copertina sempre su lime.
POINT_THEMES = ("chiaro", "nero", "tenue")
SIDES = ("destra", "sinistra")
COVER_THEME = "lime"


@dataclass(frozen=True)
class Model:
    name: str
    # Le slide del carosello e le scene del reel, dal post composto: ognuna col suo blocco
    # (`kind`) e i suoi testi.
    carousel: Callable[[dict], list[dict]]
    reel: Callable[[dict], list[dict]]
    # Il post composto da copy.json (`copy`) e dai fatti della cartella del post: il nome, la
    # cartella e copy.json. Si ferma con le regole che non tornano.
    compose: Callable[[str, Path, dict], dict]
    # I blocchi che le slide di copy.json possono scegliere, nell'ordine dei messaggi.
    kinds: tuple[str, ...] = ()
    # Le tracce della musica e del fruscio di ogni taglio: HyperFrames mescola i suoni
    # nell'ordine della pagina, che il motore mette per traccia, e un altro ordine cambia l'audio.
    music_track: int = 3
    cut_track: Callable[[int], int] = lambda n: 3

    def reel_seconds(self, post: dict) -> float:
        """Quanto dura il reel: la somma delle sue scene."""
        return sum(CATALOG[scene["kind"]].seconds(scene, post) for scene in self.reel(post))

    def first_scene(self, copy: dict) -> float:
        """Quanto dura la prima scena del reel, da copy.json anche non composto: la chiede al suo
        blocco, col gancio senza le emoji (vuoto, se copy.json non ne ha uno)."""
        post = copy | {"hook_text": hook_text(copy.get("hook", ""))}
        scene = self.reel(post)[0]
        return CATALOG[scene["kind"]].seconds(scene, post)


def explained(post: dict) -> list[dict]:
    """Le slide di una spiegazione: la copertina, una per voce di `slides` di copy.json (un punto,
    se non sceglie un altro blocco), coi fondi a turno e la presentatrice a destra e a sinistra se
    la slide non sceglie il lato, e il blocco di chiusura del brand pack, se ne ha uno. Una prima
    slide di un blocco che può aprire il post (un'immagine) è la copertina, su lime, al posto di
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
    # Le regole della spiegazione leggono questo modulo: si importano solo quando servono.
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
    """I modelli della cartella `folder` di un brand pack, uno per file con `MODEL`, letti una
    volta per processo."""
    prefix = f"_brand_models_{zlib.crc32(str(folder).encode()):08x}"
    found = []
    for file in sorted(folder.glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"{prefix}.{file.stem}", file)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        if not isinstance(getattr(module, "MODEL", None), Model):
            raise brand.BrandError(f"{file}: un modello del brand pack ha MODEL, un Model")
        if module.MODEL.name == SPIEGAZIONE.name:
            raise brand.BrandError(f"{file}: «{SPIEGAZIONE.name}» è già il modello del motore")
        found.append(module.MODEL)
    return tuple(found)


def all_models() -> tuple[Model, ...]:
    """I modelli del progetto: quelli del brand pack, poi la spiegazione."""
    folder = brand.current().models
    return (*(_pack_models(folder) if folder else ()), SPIEGAZIONE)


def model_of(post: dict) -> Model:
    """Il modello di un post, da copy.json (anche non composto): la spiegazione o il modello di
    default del brand pack (`[models].default` di brand.toml)."""
    if post.get("format") == EXPLAINER:
        return SPIEGAZIONE
    default = brand.current().default_model
    for model in all_models():
        if model.name == default:
            return model
    sys.exit(
        f"il brand pack non ha il modello di un post senza «format» ([models].default di "
        f"brand.toml: «{default}»)"
    )
