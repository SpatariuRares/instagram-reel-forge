"""Il brand pack (#406): brand.toml nella cartella del brand (`folders.brand` di reelforge.toml)
dice tutto quello che nei progetti è del marchio. I percorsi sono relativi alla radice del
progetto, la cartella di reelforge.toml: per Auxio puntano ai token e ai font del sito, così sito
e pagina restano allineati. Se il file o un campo manca il motore si ferma con `BrandError`.

    [identity]
    name = "Auxio"                       # il nome nello spazio del marchio di ogni blocco
    mark = "social/assets/brand/marchio.svg"  # il logo, un SVG col suo viewBox

    [style]
    tokens = "frontend/src/design-system/tokens.css"  # le variabili CSS dei colori e dei testi
    sfx = "social/assets/audio/sfx"      # facoltativa: gli effetti che i blocchi suonano
                                         # (senza, quelli del motore, reelforge/assets/audio/sfx)
    music = "social/assets/audio/music"  # facoltativa: i brani del reel

    [style.fonts.display]                # i titoli; [style.fonts.body] per il testo
    family = "Mona Sans Variable"
    file = "frontend/node_modules/…/mona-sans-latin-wdth-normal.woff2"
    weight = "200 900"                   # un intervallo per un font variabile
    stretch = "75% 125%"                 # facoltativo

    [presenter]                          # facoltativa: senza, i blocchi la tolgono
    folder = "social/assets/brand/presentatrice"  # una cartella per outfit
    base_outfit = "base"
    poses = ["presenta", "ciao", …]      # nell'ordine del foglio del personaggio
    expressions = [["arrabbiata", …], …] # un elenco per foglio di espressioni

    [presenter.roles]                    # la posa che un blocco chiede per ruolo
    greet = "ciao"
    celebrate = "festeggia"

    [blocks]                             # facoltativa: i blocchi del brand pack (#407)
    folder = "social/assets/brand/blocks"  # una cartella per blocco, come reelforge/blocks/

    [models]                             # facoltativa: i modelli del brand pack
    folder = "social/assets/brand/models"  # un file per modello, con MODEL
    default = "startup"                  # il modello di un post senza `format` in copy.json
    closing = "chiusura"                 # il blocco che chiude una spiegazione
    examples = "social/assets/brand/esempi"  # facoltativa: un post d'esempio per modello, in
                                         # <examples>/<modello>/, per l'anteprima e il riferimento

    [cover]                              # facoltativa: la grafica di sfondo delle copertine
    art = "pacchetto.modulo"             # un modulo con art(project, post, cf, content)

    [facts]                              # facoltativa: i campi in più dei fatti, col tipo
    places = "strings"                   # string, strings, boolean, points o mapping

I blocchi e i modelli del brand pack hanno lo stesso contratto di quelli del motore: un blocco è
una cartella col suo nome, con `BLOCK` in __init__.py (blocks.Block) e le sue parti; un modello è
un file Python con `MODEL` (models.Model). Il catalogo li carica da qui (blocks.catalog_of,
models.all_models). La grafica delle copertine la scrive in assets/ il modulo di `cover.art`
(art.svg, la sagoma, e cover.css, le sue misure): senza, le copertine non hanno grafica.
"""

import html
import importlib
import re
import textwrap
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from types import MappingProxyType

from . import config
from .config import ConfigError
from .facts import CORE, FIELD_TYPES
from .paths import ASSETS

# Gli effetti sonori del motore, per un brand pack che non dichiara i suoi (`style.sfx`).
ENGINE_SFX = ASSETS / "audio/sfx"

FILE = "brand.toml"
# I due font dei modelli: i titoli (`.display`) e il testo.
FONT_ROLES = ("display", "body")
# Il segno di un SVG: il suo viewBox e quello che ha dentro.
SVG = re.compile(r"<svg\b[^>]*?\bviewBox=\"([^\"]+)\"[^>]*>(.*)</svg>", re.DOTALL)


class BrandError(ConfigError):
    """Il brand pack manca, non si legge o gli manca un campo: il messaggio dice quale."""


@dataclass(frozen=True)
class Font:
    role: str
    family: str
    file: Path
    weight: str
    stretch: str | None = None

    @property
    def face(self) -> str:
        """La regola @font-face del font, nello <style> di una pagina: hyperframes render
        incorpora solo i font dichiarati lì. Un intervallo di pesi è un font variabile."""
        lines = [f"font-family: '{self.family}';", f"font-weight: {self.weight};"]
        if self.stretch:
            lines.append(f"font-stretch: {self.stretch};")
        kind = "woff2-variations" if " " in self.weight.strip() else "woff2"
        lines.append(f"src: url('assets/fonts/{self.file.name}') format('{kind}');")
        return "@font-face {\n" + textwrap.indent("\n".join(lines), "  ") + "\n}\n"


@dataclass(frozen=True)
class Presenter:
    """La presentatrice: una cartella per outfit, una PNG per posa o espressione."""

    folder: Path
    base_outfit: str
    poses: tuple[str, ...]
    expression_sheets: tuple[tuple[str, ...], ...]
    roles: Mapping[str, str]

    @property
    def expressions(self) -> tuple[str, ...]:
        return tuple(name for sheet in self.expression_sheets for name in sheet)


@dataclass(frozen=True)
class Brand:
    folder: Path
    name: str
    mark: Path
    tokens: Path
    fonts: tuple[Font, ...]
    sfx: Path
    music: Path | None = None
    presenter: Presenter | None = None
    # I blocchi e i modelli del brand pack (#407): le loro cartelle, il modello di un post che non
    # ne sceglie uno e il blocco che chiude una spiegazione.
    blocks: Path | None = None
    models: Path | None = None
    default_model: str | None = None
    closing: str | None = None
    # Un post d'esempio per modello del brand pack, in <examples>/<modello>/ (render.preview).
    examples: Path | None = None
    # La grafica di sfondo delle copertine: art(project, post, cf, content) la scrive in assets/.
    art: Callable[[Path, dict, str, Path], None] | None = None
    # I campi in più dei fatti che leggono i suoi blocchi e modelli, col loro tipo (facts.py).
    facts: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))

    @property
    def header(self) -> str:
        """Lo spazio del marchio di un blocco: il logo e il nome."""
        return (
            '<div class="brand"><svg class="mark" aria-hidden="true"><use href="#mark" /></svg>'
            f'<span class="display">{html.escape(self.name, quote=False)}</span></div>'
        )

    @property
    def symbol(self) -> str:
        """Il logo come <symbol id="mark">, disegnato una volta per pagina e usato dai blocchi."""
        found = SVG.search(self.mark.read_text())
        if not found:
            raise BrandError(f"{self.mark}: il marchio è un SVG con il suo viewBox")
        inner = textwrap.dedent(found[2].strip("\n")).strip()
        return (
            f'<symbol id="mark" viewBox="{found[1]}">\n{textwrap.indent(inner, "  ")}\n</symbol>\n'
        )

    @property
    def font_faces(self) -> str:
        return "".join(font.face for font in self.fonts)

    @property
    def font_stacks(self) -> str:
        """Le pile dei font dei modelli, coi soli file caricati: le riserve di sistema dei token
        il renderer non le ha."""
        stacks = "".join(
            f"  --font-{font.role}: '{font.family}', sans-serif;\n" for font in self.fonts
        )
        return ":root {\n" + stacks + "}\n"


def load(folder: Path, root: Path) -> Brand:
    """Il brand pack della cartella `folder`, coi percorsi relativi alla radice `root`."""
    file = folder / FILE
    try:
        data = tomllib.loads(file.read_text())
    except FileNotFoundError as error:
        raise BrandError(f"manca {file}: il brand pack dice nome, marchio, token e font") from error
    except OSError as error:
        raise BrandError(f"{file}: non si legge ({error.strerror or error})") from error
    except tomllib.TOMLDecodeError as error:
        raise BrandError(f"{file}: non è TOML valido ({error})") from error

    def table(*keys: str) -> dict | None:
        found = data
        for key in keys:
            found = found.get(key) if isinstance(found, dict) else None
        return found if isinstance(found, dict) else None

    def text(where: tuple[str, ...], key: str, meaning: str) -> str:
        value = (table(*where) or {}).get(key)
        if not isinstance(value, str) or not value.strip():
            raise BrandError(f"{file}: manca {'.'.join((*where, key))} ({meaning}), una stringa")
        return value

    def path(where: tuple[str, ...], key: str, meaning: str) -> Path:
        return root / text(where, key, meaning)

    def optional(where: tuple[str, ...], key: str) -> str | None:
        value = (table(*where) or {}).get(key)
        return value if isinstance(value, str) and value.strip() else None

    def folder_of(name: str) -> Path | None:
        """La cartella di [blocks] o [models], se il brand pack ne ha una."""
        if table(name) is None:
            return None
        return path((name,), "folder", f"la cartella dei {name} del brand pack")

    def optional_folder(where: tuple[str, ...], key: str) -> Path | None:
        found = optional(where, key)
        return root / found if found else None

    fonts = tuple(
        Font(
            role=role,
            family=text(("style", "fonts", role), "family", "la famiglia del font"),
            file=path(("style", "fonts", role), "file", "il file woff2 del font"),
            weight=text(("style", "fonts", role), "weight", "i pesi del font"),
            stretch=optional(("style", "fonts", role), "stretch"),
        )
        for role in FONT_ROLES
    )
    return Brand(
        folder=folder,
        name=text(("identity",), "name", "il nome del marchio"),
        mark=path(("identity",), "mark", "il logo, un SVG"),
        tokens=path(("style",), "tokens", "il file dei token CSS"),
        fonts=fonts,
        sfx=optional_folder(("style",), "sfx") or ENGINE_SFX,
        music=optional_folder(("style",), "music"),
        presenter=_presenter(file, table("presenter"), root),
        blocks=folder_of("blocks"),
        models=folder_of("models"),
        default_model=optional(("models",), "default"),
        closing=optional(("models",), "closing"),
        examples=optional_folder(("models",), "examples"),
        art=_art(file, optional(("cover",), "art")),
        facts=_facts(file, table("facts") or {}),
    )


def _art(file: Path, name: str | None) -> Callable | None:
    """La funzione `art` del modulo di [cover], se il brand pack ne ha uno."""
    if name is None:
        return None
    try:
        module = importlib.import_module(name)
    except ImportError as error:
        raise BrandError(f"{file}: cover.art è «{name}», un modulo che non si importa") from error
    if not callable(getattr(module, "art", None)):
        raise BrandError(f"{file}: cover.art è «{name}», un modulo senza art()")
    return module.art


def _facts(file: Path, data: dict) -> Mapping[str, str]:
    """I campi in più dei fatti di [facts], col loro tipo: mai uno del nucleo."""
    for name, kind in data.items():
        if name in CORE:
            raise BrandError(f"{file}: facts.{name} è del nucleo dei fatti, non si dichiara")
        if not isinstance(kind, str) or kind not in FIELD_TYPES:
            raise BrandError(
                f"{file}: facts.{name} è «{kind}», ma i tipi sono {', '.join(FIELD_TYPES)}"
            )
    return MappingProxyType(dict(data))


def _presenter(file: Path, data: dict | None, root: Path) -> Presenter | None:
    """La presentatrice di [presenter], se il brand pack ne ha una."""
    if data is None:
        return None

    def names(key: str, value: object) -> tuple[str, ...]:
        if (
            not isinstance(value, list)
            or not value
            or not all(isinstance(name, str) and name for name in value)
        ):
            raise BrandError(f"{file}: presenter.{key} è un elenco di nomi")
        return tuple(value)

    for key in ("folder", "base_outfit"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise BrandError(f"{file}: manca presenter.{key}, una stringa")
    poses = names("poses", data.get("poses"))
    sheets = data.get("expressions", [])
    if not isinstance(sheets, list):
        raise BrandError(f"{file}: presenter.expressions è un elenco di fogli")
    expression_sheets = tuple(names("expressions", sheet) for sheet in sheets)
    roles = data.get("roles", {})
    if not isinstance(roles, dict):
        raise BrandError(f"{file}: presenter.roles è una tabella ruolo = posa")
    for role, pose in roles.items():
        if pose not in poses:
            raise BrandError(
                f"{file}: presenter.roles.{role} è «{pose}», che non è tra presenter.poses"
            )
    return Presenter(
        folder=root / data["folder"],
        base_outfit=data["base_outfit"],
        poses=poses,
        expression_sheets=expression_sheets,
        roles=MappingProxyType(dict(roles)),
    )


@cache
def current() -> Brand:
    """Il brand pack del progetto della cartella corrente, letto una volta per processo."""
    project = config.project()
    return load(project.brand, project.root)
