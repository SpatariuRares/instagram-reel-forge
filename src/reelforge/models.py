"""I modelli di esempio (README, «I modelli»): come un post diventa una sequenza di blocchi del
catalogo (social/blocks/), nel carosello e nel reel. Un post su una startup usa «startup», una
spiegazione (`"format": "explainer"` in copy.json) «spiegazione». Un modello sceglie solo i
blocchi e le loro opzioni (il fondo, il lato della presentatrice): come sono fatti lo dicono i
blocchi."""

from collections.abc import Callable
from dataclasses import dataclass

from blocks import CATALOG

EXPLAINER = "explainer"
# Senza `slides` in copy.json, le slide di sempre di una startup; il reel ha sempre queste scene.
DEFAULT_SLIDES = ({"kind": "gancio"}, {"kind": "chi"}, {"kind": "dove"}, {"kind": "sito"})
# I fondi dei punti di una spiegazione, a turno, e il lato della presentatrice, alterno.
POINT_THEMES = ("chiaro", "nero", "tenue")
SIDES = ("destra", "sinistra")


@dataclass(frozen=True)
class Model:
    name: str
    # Le slide del carosello e le scene del reel, dal post composto: ognuna col suo blocco
    # (`kind`) e i suoi testi.
    carousel: Callable[[dict], list[dict]]
    reel: Callable[[dict], list[dict]]
    # I blocchi che le slide di copy.json possono scegliere, nell'ordine dei messaggi.
    kinds: tuple[str, ...] = ()
    # Le tracce della musica e del fruscio di ogni taglio: HyperFrames mescola i suoni
    # nell'ordine della pagina, che build.py mette per traccia, e un altro ordine cambia l'audio.
    music_track: int = 3
    cut_track: Callable[[int], int] = lambda n: 3

    def reel_seconds(self, post: dict) -> float:
        """Quanto dura il reel: la somma delle sue scene."""
        return sum(CATALOG[scene["kind"]].seconds(scene, post) for scene in self.reel(post))


def points(post: dict) -> list[dict]:
    """I punti di una spiegazione, uno per slide di copy.json, coi fondi a turno e la
    presentatrice a destra e a sinistra."""
    return [
        dict(slide, kind="punto", theme=POINT_THEMES[n % 3], side=SIDES[n % 2])
        for n, slide in enumerate(post["slides"])
    ]


STARTUP = Model(
    name="startup",
    # Le slide le sceglie copy.json, già controllate e coi loro fondi (rules.slides_of).
    carousel=lambda post: post["slides"],
    reel=lambda post: [dict(slide) for slide in DEFAULT_SLIDES],
    kinds=("gancio", "chi", "dove", "sito", "numero", "fatto", "domanda", "lista", "foto"),
    cut_track=lambda n: 3 + 2 * n,
)
SPIEGAZIONE = Model(
    name="spiegazione",
    carousel=lambda post: [{"kind": "copertina"}, *points(post), {"kind": "chiusura"}],
    reel=lambda post: [{"kind": "copertina"}, *points(post), {"kind": "chiusura"}],
    music_track=4,
)
MODELS = (STARTUP, SPIEGAZIONE)


def model_of(post: dict) -> Model:
    """Il modello di un post, da copy.json (anche non composto)."""
    return SPIEGAZIONE if post.get("format") == EXPLAINER else STARTUP
