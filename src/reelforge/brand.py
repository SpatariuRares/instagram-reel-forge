"""Il brand pack (#406): brand.toml nella cartella del brand (`folders.brand` di reelforge.toml)
dice tutto quello che nei progetti è del marchio. I percorsi sono relativi alla radice del
progetto, la cartella di reelforge.toml: per Auxio puntano ai token e ai font del sito, così sito
e pagina restano allineati. Se il file o un campo manca il motore si ferma con `BrandError`.

    [identity]
    name = "Auxio"                       # il nome nello spazio del marchio di ogni blocco
    mark = "social/assets/brand/marchio.svg"  # il logo, un SVG col suo viewBox

    [style]
    tokens = "frontend/src/design-system/tokens.css"  # le variabili CSS dei colori e dei testi
    sfx = "social/assets/audio/sfx"      # gli effetti che i blocchi suonano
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
"""

import html
import re
import textwrap
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import MappingProxyType

from . import config
from .config import ConfigError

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
    music = optional(("style",), "music")
    return Brand(
        folder=folder,
        name=text(("identity",), "name", "il nome del marchio"),
        mark=path(("identity",), "mark", "il logo, un SVG"),
        tokens=path(("style",), "tokens", "il file dei token CSS"),
        fonts=fonts,
        sfx=path(("style",), "sfx", "la cartella degli effetti sonori"),
        music=root / music if music else None,
        presenter=_presenter(file, table("presenter"), root),
    )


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
