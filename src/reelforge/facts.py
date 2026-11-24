"""I fatti di un post (#404): facts.json dalla fonte del suo tipo di post (reelforge.toml).

La fonte è un comando del progetto: il motore lo lancia dalla radice del progetto con
l'identificativo del post in fondo, legge su stdout i fatti in JSON e ne controlla il **nucleo**:
`name`, `research[]` di `{fact, url}`, e i facoltativi `site`, `photos[]` (URL) e il profilo
Instagram (`instagram`, `instagram_site` di `{handle, url}`). I campi in più che leggono i blocchi
e i modelli del brand pack li dichiara il brand pack, col loro tipo (`[facts]` di brand.toml,
brand.py, #407): se ci sono, il motore controlla anche quelli. Quelli che nessuno dichiara passano
senza controllo. Un tipo senza fonte parte coi fatti vuoti.

Quello che la ricerca aggiunge a mano (`research`, `instagram_site`) resta da un facts.json di
prima. Un post nuovo comincia tra le bozze; uno già scritto si riscrive nella cartella del suo
stato. Se il comando fallisce, il JSON è rotto o manca un campo del nucleo, `FactsError` e nessun
file scritto.
"""

import json
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from .config import Config

FILE = "facts.json"
# I campi che la ricerca scrive a mano in facts.json: una fonte che riscrive i fatti non li perde.
KEPT = ("research", "instagram_site")
# Quanto può durare la fonte, in secondi: quella di Auxio fa due richieste all'API locale.
TIMEOUT = 300
# Un identificativo sicuro come nome di cartella e come argomento: lettere, cifre, «.», «_» e
# «-», senza «/», e non comincia con un punto («.», «..», file nascosti) o un trattino (un'opzione).
POST_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


class FactsError(Exception):
    """I fatti non si scrivono: il messaggio dice perché, e non è stato scritto niente."""


# I tipi dei campi in più che un brand pack può dichiarare, e cosa vogliono dire.
FIELD_TYPES = {
    "string": "una stringa o null",
    "strings": "un elenco di stringhe",
    "boolean": "true o false",
    "points": "un elenco di punti [x, y]",
    "mapping": "una tabella di stringhe (o null)",
}
# I campi del nucleo: un brand pack non li dichiara di nuovo.
CORE = ("name", "research", "site", "photos", "instagram", "instagram_site")


def write(
    config: Config,
    post_type: str,
    post_id: str,
    fields: Mapping[str, str] = MappingProxyType({}),
) -> Path:
    """Scrive facts.json del post `post_id` di tipo `post_type` e ne restituisce il percorso; i
    campi in più dichiarati dal brand pack (`fields`, nome e tipo) si controllano col nucleo."""
    if problem := post_id_problem(post_id):
        raise FactsError(problem)
    declared = config.post_types.get(post_type)
    if declared is None:
        names = ", ".join(config.post_types) or "nessuno"
        raise FactsError(
            f"«{post_type}» non è un tipo di post di {config.root / 'reelforge.toml'} "
            f"(post_types: {names})"
        )
    target = _folder(config, post_id) / FILE
    previous = json.loads(target.read_text()) if target.exists() else {}
    facts = {}
    if declared.facts_command:
        facts = _from_source(declared.facts_command, post_type, post_id, config.root, fields)
    facts.setdefault("research", [])
    facts |= {key: previous[key] for key in KEPT if key in previous}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(facts, ensure_ascii=False, indent=2))
    return target


def post_id_problem(post_id: str) -> str | None:
    """Perché `post_id` non è un identificativo di post sicuro (POST_ID), o None se lo è: lo
    controllano anche approve e mark-published (states.py) prima di toccare una cartella."""
    if POST_ID.fullmatch(post_id):
        return None
    return (
        f"«{post_id}» non è un identificativo di post: serve un nome di cartella di lettere, "
        "cifre, «.», «_» e «-», che comincia con una lettera o una cifra"
    )


def _folder(config: Config, post_id: str) -> Path:
    """La cartella del post, in quella del suo stato; un post nuovo tra le bozze."""
    for state in config.states:
        if (folder := config.content / state / post_id).is_dir():
            return folder
    return config.content / config.drafts / post_id


def _from_source(
    command: tuple[str, ...], post_type: str, post_id: str, root: Path, fields: Mapping[str, str]
) -> dict:
    """I fatti scritti dalla fonte, col nucleo controllato."""
    source = f"la fonte dei fatti di «{post_type}»"
    shown = " ".join((*command, post_id))
    try:
        done = subprocess.run(
            [*command, post_id],
            cwd=root,
            capture_output=True,
            encoding="utf-8",
            check=False,
            timeout=TIMEOUT,
        )
    except OSError as error:
        raise FactsError(f"{source} non parte: {shown} ({error})") from error
    except subprocess.TimeoutExpired as error:
        raise FactsError(f"{source} non ha finito in {TIMEOUT} s: {shown}") from error
    if done.returncode != 0:
        said = done.stderr.strip() or f"uscita {done.returncode}, senza messaggio"
        raise FactsError(f"{source} si è fermata ({shown}):\n{said}")
    try:
        facts = json.loads(done.stdout)
    except json.JSONDecodeError as error:
        raise FactsError(f"{source} non scrive JSON valido ({error})") from error
    if not isinstance(facts, dict):
        raise FactsError(f"{source} non scrive un oggetto JSON")
    if problem := core_problem(facts) or field_problem(facts, fields):
        raise FactsError(f"i fatti scritti dalla fonte di «{post_type}» non vanno: {problem}")
    return facts


def core_problem(facts: dict) -> str | None:
    """Cosa non va nel nucleo dei fatti, col campo; None se torna."""

    def text(value: object) -> bool:
        return isinstance(value, str) and bool(value.strip())

    if not text(facts.get("name")):
        return "manca name, il nome, una stringa non vuota"
    research = facts.get("research")
    if not isinstance(research, list):
        return "manca research, l'elenco dei fatti con la fonte (anche vuoto)"
    for n, found in enumerate(research):
        for key in ("fact", "url"):
            if not isinstance(found, dict) or not text(found.get(key)):
                return f"research[{n}].{key} manca o non è una stringa"
    if "site" in facts and not text(facts["site"]):
        return "site è l'indirizzo del sito, una stringa"
    photos = facts.get("photos", [])
    if not isinstance(photos, list) or not all(text(photo) for photo in photos):
        return "photos è un elenco di URL"
    if facts.get("instagram") is not None and not text(facts["instagram"]):
        return "instagram è il profilo Instagram, una stringa o null"
    if "instagram_site" in facts:
        profile = facts["instagram_site"]
        for key in ("handle", "url"):
            if not isinstance(profile, dict) or not text(profile.get(key)):
                return f"instagram_site.{key} manca o non è una stringa"
    return None


def field_problem(facts: dict, fields: Mapping[str, str]) -> str | None:
    """Cosa non va nei campi in più dichiarati dal brand pack (`fields`, nome e tipo), col campo;
    None se torna. Un campo dichiarato che manca va bene: ogni tipo di post ha i suoi."""

    def text(value: object) -> bool:
        return isinstance(value, str) and bool(value.strip())

    def number(value: object) -> bool:
        return isinstance(value, int | float) and not isinstance(value, bool)

    valid = {
        "string": lambda value: value is None or text(value),
        "strings": lambda value: isinstance(value, list) and all(map(text, value)),
        "boolean": lambda value: isinstance(value, bool),
        "points": lambda value: (
            isinstance(value, list)
            and all(
                isinstance(point, list) and len(point) == 2 and all(map(number, point))
                for point in value
            )
        ),
        "mapping": lambda value: (
            isinstance(value, dict) and all(item is None or text(item) for item in value.values())
        ),
    }
    for name, kind in fields.items():
        if name in facts and not valid[kind](facts[name]):
            return f"{name} è {FIELD_TYPES[kind]}, come lo dichiara il brand pack"
    return None
