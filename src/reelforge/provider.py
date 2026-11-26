"""`reelforge provider`: the Provider of each kind of work of the project, from reelforge.toml,
and the ones the engine knows (config.PROVIDERS).

`reelforge provider set <kind> <name>` changes the Provider of a kind in [providers]: it rewrites
only the value on the line of that kind, so the rest of the file stays byte-identical, comments
included. The new text is read the way the engine reads reelforge.toml before it is written: on
any stop the file is unchanged."""

import re
import sys
from dataclasses import MISSING, fields
from pathlib import Path

from .config import (
    IMAGE_SETTINGS,
    PROVIDERS,
    ConfigError,
    find,
    load,
    parse,
    provider_problem,
    toml,
)

# The required settings of each Speech Provider in its section of the brand pack voice file, with
# what each one is: the required fields of the adapters of the voice skill
# (skills/voice/scripts/speech_providers.py), which the engine does not import; a test keeps
# them the same.
VOICE_SECTIONS = {
    "elevenlabs": {"voice_id": "the id of the voice at ElevenLabs (My Voices, or the API)"},
    "openai-compatible": {
        "url": "the address of the server, without /v1",
        "voice": "the name of the voice on the server",
        "model": "the Speech Model of the server",
    },
}


def main(argv: list[str]) -> None:
    """`reelforge provider [set <kind> <name>]`."""
    try:
        match argv:
            case []:
                print(listed())
            case ["set", kind, name]:
                print(set_provider(find(Path.cwd().resolve()), kind, name))
            case _:
                sys.exit("usage: reelforge provider [set <kind> <name>]")
    except ConfigError as error:
        sys.exit(str(error))


def listed() -> str:
    """One line per kind: its Provider in the project and the ones the engine knows."""
    current = load(Path.cwd()).providers
    kinds = max(map(len, PROVIDERS))
    names = max(map(len, current.values()))
    return "\n".join(
        f"{kind:<{kinds}}  {current[kind]:<{names}}  (known: {', '.join(known)})"
        for kind, known in PROVIDERS.items()
    )


def set_provider(file: Path, kind: str, name: str) -> str:
    """Makes `name` the Provider of `kind` in `file`; the line that says what changed. A wrong
    kind or name stops with the line of reelforge.toml, and so does a new text the engine could
    not read: the file is written only once the engine reads it."""
    if problem := provider_problem(kind, name):
        raise ConfigError(f"{file}: {problem}")
    # As bytes are written, line ends included: only the changed line differs.
    before = file.read_text(encoding="utf-8", newline="")
    data = toml(file, before)
    # The current Provider from the file as it is, even if it does not load as a whole: the
    # change may be what puts it right.
    table = data.get("providers")
    if (table if isinstance(table, dict) else {}).get(kind, PROVIDERS[kind][0]) == name:
        return f"{file}: providers.{kind} is already «{name}»: nothing changed"
    if missing := missing_settings(data, kind, name):
        raise ConfigError(
            f"{file}: providers.{kind} «{name}» needs its settings in [{kind}.{name}]: add "
            f"{missing}, then run again; nothing changed"
        )
    after = edited(before, kind, name)
    try:
        parse(file, after)
    except ConfigError as error:
        raise ConfigError(f"{error} (with providers.{kind} = «{name}»; nothing changed)") from None
    file.write_text(after, encoding="utf-8", newline="")
    said = f"{file}: providers.{kind} is now «{name}»"
    if kind == "speech":
        keys = [f"{key} ({what})" for key, what in VOICE_SECTIONS[name].items()]
        said += (
            f"\nthe brand pack voice file (speech_voice in [knowledge]) needs the section "
            f"[{name}], if it does not have it yet, with {_listed(keys)}"
        )
    return said


def missing_settings(data: dict, kind: str, name: str) -> str | None:
    """What the project (the tables of its reelforge.toml) lacks of the settings the Provider
    `name` needs, its required keys with what each one is; None if it lacks none. Only the Image
    Providers have settings in reelforge.toml (IMAGE_SETTINGS)."""
    settings = IMAGE_SETTINGS.get(name) if kind == "images" else None
    if settings is None:
        return None
    table = data.get(kind)
    section = table.get(name) if isinstance(table, dict) else None
    missing = [
        f"{key.name} ({key.metadata['what']})"
        for key in fields(settings)
        if key.default is MISSING
        and not (isinstance(section, dict) and _filled(section.get(key.name)))
    ]
    if not missing:
        return None
    return _listed(missing) if isinstance(section, dict) else f"the table with {_listed(missing)}"


def _listed(items: list[str]) -> str:
    """«a», «a and b», «a, b and c»."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _filled(value: object) -> bool:
    """A setting the engine accepts: a non-empty string."""
    return isinstance(value, str) and bool(value.strip())


# The header of the [providers] table, and the header of any table: where the table ends.
TABLE = re.compile(r"^[ \t]*\[[ \t]*providers[ \t]*\][ \t]*(#[^\r\n]*)?(?=\r?$)", re.M)
HEADER = re.compile(r"^[ \t]*\[", re.M)
# A line with a key and its value, not a comment nor a blank line. Both end before the line
# end, \n or \r\n.
ENTRY = re.compile(r"^[ \t]*[^\s#][^\r\n]*", re.M)


def edited(text: str, kind: str, name: str) -> str:
    """`text` with `name` as the value of `kind` in its [providers] table: the value on the line
    of the kind replaced; without it, a line after the last one of the table; without the table,
    the table at the end."""
    eol = "\r\n" if "\r\n" in text else "\n"
    line = f'{kind} = "{name}"'
    table = TABLE.search(text)
    if table is None:
        return _after(text, len(text), f"{eol}[providers]{eol}{line}", eol)
    following = HEADER.search(text, table.end())
    end = following.start() if following else len(text)
    key = re.compile(
        rf"^[ \t]*[\"']?{re.escape(kind)}[\"']?[ \t]*=[ \t]*(\"[^\"\n]*\"|'[^'\n]*')", re.M
    )
    if found := key.search(text, table.end(), end):
        return text[: found.start(1)] + f'"{name}"' + text[found.end(1) :]
    entries = list(ENTRY.finditer(text, table.end(), end))
    return _after(text, entries[-1].end() if entries else table.end(), line, eol)


def _after(text: str, at: int, lines: str, eol: str) -> str:
    """`text` with `lines` on their own lines after the line that ends at `at`, with the line
    end `eol` of the file."""
    rest = text[at:]
    head = text[:at] + (eol if rest.startswith(eol) else "")
    rest = rest.removeprefix(eol)
    return head + ("" if head.endswith("\n") or not head else eol) + lines + eol + rest
