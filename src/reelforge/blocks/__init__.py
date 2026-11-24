"""Il catalogo dei blocchi di un post (README, «I blocchi»): una cartella per blocco, con la sua
resa nel carosello (carousel.html, carousel.css) e nel reel (reel.html, reel.css, reel.js) e, in
__init__.py, le sue regole e le sue misure (BLOCK). La pagina e le regole comuni a tutti i blocchi
di un formato stanno in reelforge/formats/. Aggiungere un blocco è aggiungere una cartella.

Il catalogo (CATALOG) ha i blocchi del motore, in questa cartella, e quelli del brand pack (#407,
`[blocks]` di brand.toml), con lo stesso contratto: una cartella per blocco, col `BLOCK` in
__init__.py che importa da qui (`from blocks import Block`). Un blocco del brand pack non può
avere il nome di uno del motore.

Nei frammenti HTML i testi sono quelli d'esempio: il motore ci scrive quelli del post nei posti
segnati da un commento (<!-- tag -->…<!-- /tag -->) e negli elementi con data-var-text, le variabili
della composizione. L'elemento radice ha data-block col nome del blocco, che lega al blocco il suo
CSS (il motore lo mette dentro :where([data-block="…"])) e il suo reel.js (blocks.<nome>).

Quello che è del marchio viene dal brand pack (reelforge/brand.py), mai dai frammenti: lo spazio
del marchio in alto è `<!-- marchio -->`, che il motore riempie con logo e nome; il logo altrove è
`<use href="#mark" />`; la presentatrice è `assets/presenter/<ruolo>.png`, con la posa che il brand
pack dà a quel ruolo, e senza presentatrice nel brand pack l'elemento che la mostra se ne va.
"""

import html
import importlib
import importlib.util
import re
import sys
import zlib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path, PurePath
from urllib.parse import urlsplit

from reelforge import brand
from reelforge.texts import MAX_WORDS, too_long, unknown_numbers

FOLDER = Path(__file__).parent
FORMATS = ("carousel", "reel")
# I fondi di una slide (`theme` in copy.json) e la loro classe nei frammenti.
THEME_CLASSES = {
    "lime": "slide--lime",
    "chiaro": "slide--light",
    "nero": "slide--ink",
    "tenue": "slide--soft",
}
THEME = re.compile(r"slide--\w+")
# I posti dei testi di una slide nei frammenti.
SLOT = re.compile(
    r"<!-- (tag|title|card|value|label|source|text|question|caption) -->(.*?)<!-- /\1 -->",
    re.DOTALL,
)
# Dove la resa copia le illustrazioni di una spiegazione, dentro il progetto.
ILLUSTRATIONS = "assets/illustrations"
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
# Un'immagine che ha già dentro la presentatrice (un meme): la slide non la mostra una seconda volta
# (README, «Le immagini a tutta pagina»).
IMAGE_HAS_PRESENTER = "image_has_presenter"


@dataclass(frozen=True)
class Check:
    """Quello che serve ai controlli di una slide: come chiamarla nei messaggi («slide 2 (numero)»),
    i fatti della ricerca per URL, le foto dei Dati comunicati e la slide prima, se c'è."""

    where: str
    research: Mapping[str, str]
    photos: list[str] = field(default_factory=list)
    previous: Mapping | None = None


@dataclass(frozen=True)
class Fill:
    """Quello che serve per scrivere una slide nel suo frammento: il formato, il progetto in cui
    va (per le foto) e il post composto (le Sedi, per i pin)."""

    format: str
    project: Path
    post: Mapping


def no_problems(slide: dict, check: Check) -> list[str]:
    return []


def image_problems(slide: dict, where: str) -> list[str]:
    """Le regole dell'immagine di una slide (`image`): solo il nome di un PNG, un JPEG o un WebP
    della cartella del post, dove lo cerca `content.composed`; la resa lo copia da lì, mai da
    altrove."""
    image = str(slide["image"])
    if PurePath(image).name != image or image.startswith("."):
        return [f"{where}: «image» è il nome di un file nella cartella del post"]
    if PurePath(image).suffix.lower() not in IMAGE_SUFFIXES:
        return [f"{where}: «image» è un PNG, un JPEG o un WebP"]
    return []


def standard_fill(source: str, slide: dict, fill: Fill) -> str:
    """I testi della slide nei loro posti (una `caption` che manca svuota il suo) e il fondo, se la
    slide ne ha uno."""
    shown = dict(slide, caption=slide.get("caption", ""))
    if "source" in slide:
        shown["source"] = urlsplit(slide["source"]).hostname.removeprefix("www.")
    source = SLOT.sub(lambda slot: slot_html(slot[1], shown, slot[2]), source)
    return with_theme(source, slide)


def with_theme(source: str, slide: dict) -> str:
    """Il fondo della slide al posto di quello d'esempio, sull'elemento radice."""
    if "theme" not in slide:
        return source
    return THEME.sub(THEME_CLASSES[slide["theme"]], source, count=1)


def slot_html(slot: str, slide: dict, default: str = "") -> str:
    """Il testo di un posto del frammento; se la slide non lo scrive (l'etichetta), resta quello
    d'esempio. La card mostra il contenuto della slide: una lista, una cifra, un'illustrazione o il
    testo."""
    if slot != "card":
        return html.escape(str(slide[slot]), quote=False) if slot in slide else default
    if "items" in slide:
        rows = "".join(
            f'<li><span class="bullet">{bullet}</span><span>{html.escape(row, quote=False)}'
            "</span></li>"
            for bullet, row in slide["items"]
        )
        return f'<ul class="card list">{rows}</ul>'
    if "value" in slide:
        source = urlsplit(slide["source"]).hostname.removeprefix("www.")
        return (
            f'<div class="card figure-card"><p class="figure display">'
            f"{html.escape(slide['value'], quote=False)}</p>"
            f'<p class="figure-label">{html.escape(slide["label"], quote=False)}</p>'
            f'<p class="source">Fonte: {source}</p></div>'
        )
    if "image" in slide:
        caption = slide.get("caption")
        return (
            '<figure class="card illustration-card">'
            f'<img class="illustration" src="{ILLUSTRATIONS}/{html.escape(slide["image"])}" alt="">'
            + (
                f'<figcaption class="illustration-caption">{html.escape(caption, quote=False)}'
                "</figcaption>"
                if caption
                else ""
            )
            + "</figure>"
        )
    if "text" in slide:
        return f'<p class="card">{html.escape(slide["text"], quote=False)}</p>'
    return default


@dataclass(frozen=True)
class Block:
    """Un blocco del catalogo: le sue regole, le sue misure e come si scrive una slide nel suo
    frammento. Le parti HTML, CSS e JS stanno nella cartella col suo nome."""

    name: str
    # Il fondo: fisso (`theme`) o, se è a scelta, il primo dei preferiti (`themes`) diverso dalle
    # slide accanto. Un blocco senza nessuno dei due ha il fondo del suo frammento.
    theme: str | None = None
    themes: tuple[str, ...] = ()
    # Al più una volta nel post.
    once: bool = False
    # Può aprire il post: come prima slide fa da copertina, al posto di quella del modello
    # (models.py), e la sua resa lo sa dal campo `cover` che le aggiunge il modello.
    opens: bool = False
    # I campi che la slide deve avere, e il tetto di parole dei suoi testi.
    fields: tuple[str, ...] = ()
    words: Mapping[str, int] = field(default_factory=lambda: MAX_WORDS)
    # Le regole sue, dopo quelle comuni di una slide su una startup (standard_problems); o, in
    # `check`, tutte le regole della slide, al posto di quelle comuni.
    problems: Callable[[dict, Check], list[str]] = no_problems
    check: Callable[[dict, Check], list[str]] | None = None
    # Come si scrive una slide nel frammento del blocco, nel carosello e nel reel.
    fill: Callable[[str, dict, Fill], str] = standard_fill
    # Le variabili della composizione che il blocco mostra (data-var-text), coi valori d'esempio
    # dei frammenti: il motore ci scrive quelli del post.
    variables: tuple[dict, ...] = ()
    # Nel reel: i ruoli delle pose della presentatrice che usa sempre (presenter.roles del brand
    # pack: `greet`, `celebrate`, …), quanto dura la sua scena (dalla slide
    # e dal post composto) e quando suonano i suoi effetti, se non all'ora scritta nel frammento.
    poses: tuple[str, ...] = ()
    seconds: Callable[[dict, Mapping], float] | None = None
    sounds: Callable[[float], dict[str, float]] = lambda seconds: {}
    # La cartella delle sue parti: in reelforge/blocks/ per quelli del motore, nella cartella dei
    # blocchi del brand pack per i suoi (la mette il catalogo).
    folder: Path | None = None

    def __post_init__(self) -> None:
        if self.folder is None:
            object.__setattr__(self, "folder", FOLDER / self.name)

    @property
    def formats(self) -> tuple[str, ...]:
        """I formati in cui il blocco ha una resa: il carosello, il reel o tutti e due."""
        return tuple(format for format in FORMATS if (self.folder / f"{format}.html").exists())

    def part(self, format: str, suffix: str) -> str:
        """Una parte del blocco in un formato (html, css o js); vuota se non c'è."""
        path = self.folder / f"{format}.{suffix}"
        return path.read_text() if path.exists() else ""

    def problems_of(self, slide: dict, check: Check) -> list[str]:
        """Le regole che una slide di questo blocco non rispetta."""
        return self.check(slide, check) if self.check else self.standard_problems(slide, check)

    def standard_problems(self, slide: dict, check: Check) -> list[str]:
        """Le regole di una slide su una startup, poi quelle del blocco: i campi, il tetto di
        parole, il fondo, e le cifre solo dai fatti della ricerca, quello della sua fonte se ne ha
        una."""
        where = check.where
        missing = [name for name in self.fields if not slide.get(name)]
        if missing:
            return [f"{where}: manca {', '.join(missing)}"]
        problems = too_long(slide, where, self.words)
        theme = slide.get("theme")
        if theme is not None and theme not in THEME_CLASSES:
            problems.append(
                f"{where}: fondo «{theme}» sconosciuto, sono {', '.join(THEME_CLASSES)}"
            )
        if self.theme and theme not in (None, self.theme):
            problems.append(f"{where}: il fondo è sempre «{self.theme}»")
        if "source" in slide and slide["source"] not in check.research:
            return [*problems, f"{where}: la fonte non è tra i fatti di research in facts.json"]
        unknown = unknown_numbers(slide, check.research)
        if unknown:
            problems.append(f"{where}: {', '.join(unknown)} non è nei fatti della ricerca")
        return problems + self.problems(slide, check)


def variable(id: str, label: str, default: str) -> dict:
    """Una variabile della composizione di HyperFrames, col valore d'esempio del frammento."""
    return {"id": id, "type": "string", "label": label, "default": default}


def _engine() -> dict[str, Block]:
    names = sorted(path.parent.name for path in FOLDER.glob("*/__init__.py"))
    return {name: importlib.import_module(f"{__name__}.{name}").BLOCK for name in names}


# I blocchi del motore, in reelforge/blocks/.
ENGINE = _engine()


@cache
def _pack_blocks(folder: Path) -> dict[str, Block]:
    """I blocchi della cartella `folder` di un brand pack, letti una volta per processo: ognuno
    importato dal suo __init__.py con un nome che non si confonde con quelli di un altro brand
    pack, e con la sua cartella."""
    found = {}
    prefix = f"_brand_blocks_{zlib.crc32(str(folder).encode()):08x}"
    for init in sorted(folder.glob("*/__init__.py")):
        name = init.parent.name
        spec = importlib.util.spec_from_file_location(f"{prefix}.{name}", init)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        found[name] = replace(module.BLOCK, folder=init.parent)
    return found


def catalog_of(pack: brand.Brand) -> dict[str, Block]:
    """Il catalogo con un brand pack: i blocchi del motore e quelli suoi, con lo stesso contratto.
    Un blocco del brand pack col nome di uno del motore si ferma con BrandError."""
    if pack.blocks is None:
        return ENGINE
    found = _pack_blocks(pack.blocks)
    for name, block in found.items():
        if name in ENGINE:
            raise brand.BrandError(
                f"{pack.blocks / name}: «{name}» è già un blocco del motore, scegli un altro nome"
            )
        if block.name != name:
            raise brand.BrandError(f"{pack.blocks / name}: il suo BLOCK si chiama «{block.name}»")
    return ENGINE | found


class Catalog(Mapping[str, Block]):
    """Il catalogo dei blocchi del progetto: quelli del motore e quelli del suo brand pack
    (brand.current), per nome."""

    def _blocks(self) -> dict[str, Block]:
        return catalog_of(brand.current())

    def __getitem__(self, name: str) -> Block:
        return self._blocks()[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._blocks())

    def __len__(self) -> int:
        return len(self._blocks())


CATALOG = Catalog()
