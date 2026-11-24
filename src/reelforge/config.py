"""La configurazione del progetto (#403): reelforge.toml alla radice del progetto, trovato risalendo
dalla cartella corrente. Dice dove stanno contenuti, rese, prove e brand pack, come si chiamano le
cartelle degli stati, il tipo di pagina e i formati prodotti di solito. Le cartelle sono relative al
file. Il motore legge le cartelle solo da qui: se il file o un campo manca si ferma con
`ConfigError`, mai con un valore indovinato.

    [folders]
    content = "social/content"    # i testi e i fatti dei post, una cartella per stato
    renders = "social/out"        # i progetti HyperFrames e le rese, rigenerabili
    examples = "social/examples"  # le prove (--esempio), mai coi post veri
    brand = "social/assets/brand" # il brand pack
    reference = "social/riferimento"  # facoltativa: la copia dei progetti degli esempi

    [states]
    drafts = "bozze"
    approved = "approvati"
    published = "pubblicati"

    [page]
    type = "educational"
    formats = ["reel", "carousel", "image"]

    [post_types.startup]           # facoltativi: i tipi di post (#404), col modello di default
    model = "startup"
    facts_command = ["python3", "social/auxio/facts.py"]  # facoltativo: la fonte dei fatti

I tipi di post sono la sola tabella facoltativa: senza, nessun tipo è dichiarato e
`reelforge facts` lo dice. Tra le cartelle è facoltativa solo `reference`, il riferimento dei
progetti degli esempi (reference.py): senza, `reelforge riferimento` dice che manca.

La fonte dei fatti è un comando, un elenco o una stringa divisa come la shell (ma senza
shell), lanciato dalla radice del progetto con l'identificativo del post in fondo: scrive su stdout
i fatti in JSON (facts.py li controlla). Senza fonte il post parte coi fatti vuoti.
"""

import shlex
import tomllib
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

FILE = "reelforge.toml"
# I tipi di pagina che il motore sa fare: per ora solo la pagina divulgativa.
PAGE_TYPES = ("educational",)
# I formati: il reel, il carosello e l'immagine singola.
FORMATS = ("reel", "carousel", "image")
FOLDERS = {
    "content": "la cartella dei contenuti",
    "renders": "la cartella delle rese",
    "examples": "la cartella delle prove",
    "brand": "la cartella del brand pack",
}
STATES = {
    "drafts": "la cartella delle bozze",
    "approved": "la cartella dei post approvati",
    "published": "la cartella dei post pubblicati",
}


@dataclass(frozen=True)
class PostType:
    """Un tipo di post: il modello di default e il comando che ne scrive i fatti, se c'è."""

    model: str
    facts_command: tuple[str, ...] | None = None


class ConfigError(Exception):
    """La configurazione manca, non si legge o le manca un campo: il messaggio dice quale."""


@dataclass(frozen=True)
class Config:
    root: Path
    content: Path
    renders: Path
    examples: Path
    brand: Path
    drafts: str
    approved: str
    published: str
    page_type: str
    formats: tuple[str, ...]
    post_types: dict[str, PostType] = field(default_factory=dict)
    # La copia versionata dei progetti degli esempi (reference.py), se il progetto ne tiene una.
    reference: Path | None = None

    @property
    def states(self) -> tuple[str, str, str]:
        return (self.drafts, self.approved, self.published)


def find(start: Path) -> Path:
    """Il reelforge.toml di `start` o della prima cartella sopra che ne ha uno."""
    for folder in (start, *start.parents):
        if (folder / FILE).is_file():
            return folder / FILE
    raise ConfigError(
        f"manca {FILE}: non c'è in {start} né in una cartella sopra. Scrivilo alla radice del "
        "progetto (reelforge/config.py ne ha un esempio)"
    )


def load(start: Path | None = None) -> Config:
    """La configurazione del progetto che contiene `start` (la cartella corrente, senza)."""
    file = find((start or Path.cwd()).resolve())
    try:
        data = tomllib.loads(file.read_text())
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{file}: non è TOML valido ({error})") from error
    except OSError as error:
        raise ConfigError(f"{file}: non si legge ({error})") from error

    def text(table: str, key: str, meaning: str) -> str:
        section = data.get(table)
        value = section.get(key) if isinstance(section, dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"{file}: manca {table}.{key} ({meaning}), una stringa non vuota")
        return value

    folders = {key: file.parent / text("folders", key, m) for key, m in FOLDERS.items()}
    reference = (data.get("folders") or {}).get("reference")
    if reference is not None and (not isinstance(reference, str) or not reference.strip()):
        raise ConfigError(
            f"{file}: folders.reference (il riferimento dei progetti degli esempi), se c'è, è "
            "una stringa non vuota"
        )
    states = {key: text("states", key, meaning) for key, meaning in STATES.items()}
    seen: set[str] = set()
    for key, name in states.items():
        if Path(name).name != name or name in (".", ".."):
            raise ConfigError(f"{file}: states.{key} è «{name}», un nome di cartella senza «/»")
        if name in seen:
            raise ConfigError(f"{file}: states.{key} è «{name}», come uno stato prima")
        seen.add(name)
    page_type = text("page", "type", "il tipo di pagina")
    if page_type not in PAGE_TYPES:
        raise ConfigError(
            f"{file}: page.type è «{page_type}», ma il motore sa fare solo {', '.join(PAGE_TYPES)}"
        )
    page = data.get("page")
    formats = page.get("formats") if isinstance(page, dict) else None
    if (
        not isinstance(formats, list)
        or not formats
        or any(f not in FORMATS for f in formats)
        or len(set(formats)) != len(formats)
    ):
        raise ConfigError(
            f"{file}: page.formats (i formati prodotti di solito) è un elenco senza ripetizioni "
            f"tra {', '.join(FORMATS)}"
        )
    return Config(
        root=file.parent,
        **folders,
        **states,
        page_type=page_type,
        formats=tuple(formats),
        post_types=_post_types(file, data.get("post_types", {})),
        reference=file.parent / reference if reference is not None else None,
    )


def _post_types(file: Path, table: object) -> dict[str, PostType]:
    """I tipi di post di [post_types], nell'ordine del file."""
    if not isinstance(table, dict):
        raise ConfigError(f"{file}: post_types è una tabella di tipi di post")
    types = {}
    for key, declared in table.items():
        where = f"post_types.{key}"
        if not isinstance(declared, dict):
            raise ConfigError(f"{file}: {where} è una tabella con model e, se c'è, facts_command")
        model = declared.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ConfigError(f"{file}: manca {where}.model (il modello di default), una stringa")
        command = declared.get("facts_command")
        if isinstance(command, str):
            command = shlex.split(command)
        if command is not None and (
            not isinstance(command, list)
            or not command
            or any(not isinstance(part, str) or not part for part in command)
        ):
            raise ConfigError(
                f"{file}: {where}.facts_command (la fonte dei fatti) è un comando non vuoto, un "
                "elenco di stringhe o una stringa"
            )
        types[key] = PostType(model, tuple(command) if command is not None else None)
    return types


@cache
def project() -> Config:
    """La configurazione del progetto della cartella corrente, letta una volta per processo."""
    return load()
