"""`reelforge provider`: the Provider of each kind of work of the project, from reelforge.toml,
and the ones the Engine knows (config.PROVIDERS, the names of the registries of registry.py).

`reelforge provider set <kind> <name>` changes the Provider of a kind in [providers]: it changes
the line of that kind or adds it (and adds the [providers] table when the file has none), and
leaves the rest of the file byte-identical, comments included. The new text is read the way the
engine reads reelforge.toml before it is written: on any stop the file is unchanged.

When providers.images is a list of Image Providers, `set images <name>` makes `name` the default:
it moves to the front of the list, the others keep their order, and one not in the list is added
in front. The list is rewritten on one line (a comment inside a list written on several lines is
lost)."""

import re
import sys
from pathlib import Path

from .config import (
    PROVIDERS,
    ConfigError,
    described,
    find,
    load,
    parse,
    parsed_tables,
    provider_problem,
    required_settings,
    voice_file_section,
)
from .registry import REGISTRIES

USAGE = "usage: reelforge provider [set <kind> <name>]"
# What a new Provider of a kind needs outside reelforge.toml, by kind: the line printed after
# the change. A kind not here needs nothing.
REMINDERS = {"speech": voice_file_section}


def main(argv: list[str]) -> None:
    """`reelforge provider [set <kind> <name>]`."""
    try:
        match argv:
            case []:
                print(overview())
            case ["set", kind, name]:
                print(set_provider(find(Path.cwd().resolve()), kind, name))
            case _:
                sys.exit(USAGE)
    except ConfigError as error:
        sys.exit(str(error))


def overview() -> str:
    """One line per kind: its Provider in the project and the ones the engine knows."""
    project = load(Path.cwd())
    current = {**project.providers, "images": ", ".join(project.image_providers)}
    kinds = max(map(len, PROVIDERS))
    names = max(map(len, current.values()))
    return "\n".join(
        f"{kind:<{kinds}}  {current[kind]:<{names}}  (known: {', '.join(known)})"
        for kind, known in PROVIDERS.items()
    )


def set_provider(file: Path, kind: str, name: str) -> str:
    """Makes `name` the Provider of `kind` in `file`; the lines that say what changed. A wrong
    kind or name stops with the line of reelforge.toml, and so does a new text the engine could
    not read: the file is written only once the engine reads it."""
    if problem := provider_problem(kind, name):
        raise ConfigError(f"{file}: {problem}")
    # As bytes are written, line ends included: only the changed line differs.
    before = file.read_text(encoding="utf-8", newline="")
    data = parsed_tables(file, before)
    if "providers" in data and TABLE.search(before) is None:
        raise ConfigError(
            f"{file}: providers is not written as a [providers] table: edit it by hand, or write "
            "it as a [providers] table; nothing changed"
        )
    # The Provider written in the file as it is, even if it does not load as a whole: the change
    # may be what puts it right. A kind left out takes its default, but has no line yet.
    written = data.get("providers", {}).get(kind)
    value: str | list[str] = name
    # After the name in the lines that report it: the rest of a list of Image Providers.
    then = ""
    if isinstance(written, list):
        # A list of Image Providers: `name` first, the others after it in their order.
        value = [name, *(other for other in written if other != name)]
        then = f", then {', '.join(map(str, value[1:]))}" if value[1:] else ""
        if written == value:
            return f"{file}: providers.{kind} is already «{name}»{then}: nothing changed"
    elif written == name:
        return f"{file}: providers.{kind} is already «{name}»: nothing changed"
    if missing := missing_settings(data, kind, name):
        raise ConfigError(
            f"{file}: providers.{kind} «{name}» needs its settings in [{kind}.{name}]: add "
            f"{missing}, then run again; nothing changed"
        )
    after = with_provider(before, kind, value)
    try:
        parse(file, after)
    except ConfigError as error:
        raise ConfigError(f"{error} (with providers.{kind} = «{name}»; nothing changed)") from None
    file.write_text(after, encoding="utf-8", newline="")
    report = f"{file}: providers.{kind} is now «{name}»{then}"
    if remind := REMINDERS.get(kind):
        report += f"\n{remind(name)}"
    return report


def missing_settings(data: dict, kind: str, name: str) -> str | None:
    """What the project (the parsed tables of its reelforge.toml) lacks of the settings the
    Provider `name` of `kind` needs, its required keys with what each one is; None if it lacks
    none or its adapter declares no settings (registry.py)."""
    settings = REGISTRIES[kind].schema(name)
    if settings is None:
        return None
    table = data.get(kind)
    section = table.get(name) if isinstance(table, dict) else None
    absent, wrong = REGISTRIES[kind].setting_problems(
        name, section if isinstance(section, dict) else {}
    )
    lacking = [key for key in required_settings(settings) if key in absent or key in wrong]
    if not lacking:
        return None
    return (
        described(lacking) if isinstance(section, dict) else f"the table with {described(lacking)}"
    )


# The header of the [providers] table, and the header of any table: where the table ends.
TABLE = re.compile(r"^[ \t]*\[[ \t]*providers[ \t]*\][ \t]*(#[^\r\n]*)?(?=\r?$)", re.M)
HEADER = re.compile(r"^[ \t]*\[", re.M)
# A line with a key and its value, not a comment nor a blank line. Both end before the line
# end, \n or \r\n.
ENTRY = re.compile(r"^[ \t]*[^\s#][^\r\n]*", re.M)


def with_provider(text: str, kind: str, value: str | list[str]) -> str:
    """`text` with `value`, a name or a list of names, as the value of `kind` in its [providers]
    table: the value on the line of the kind replaced (a list on one line); without it, a line
    after the last one of the table; without the table, the table at the end."""
    eol = "\r\n" if "\r\n" in text else "\n"
    names = [value] if isinstance(value, str) else value
    quoted = ", ".join(f'"{name}"' for name in names)
    written = quoted if isinstance(value, str) else f"[{quoted}]"
    line = f"{kind} = {written}"
    table = TABLE.search(text)
    if table is None:
        return _insert_lines(text, len(text), f"{eol}[providers]{eol}{line}", eol)
    following = HEADER.search(text, table.end())
    end = following.start() if following else len(text)
    key = re.compile(
        rf"^[ \t]*[\"']?{re.escape(kind)}[\"']?[ \t]*=[ \t]*(\"[^\"\n]*\"|'[^'\n]*'|\[[^\]]*\])",
        re.M,
    )
    if found := key.search(text, table.end(), end):
        return text[: found.start(1)] + written + text[found.end(1) :]
    entries = list(ENTRY.finditer(text, table.end(), end))
    return _insert_lines(text, entries[-1].end() if entries else table.end(), line, eol)


def _insert_lines(text: str, at: int, lines: str, eol: str) -> str:
    """`text` with `lines` on their own lines after the line that ends at `at`, with the line
    end `eol` of the file."""
    rest = text[at:]
    head = text[:at] + (eol if rest.startswith(eol) else "")
    rest = rest.removeprefix(eol)
    return head + ("" if head.endswith("\n") or not head else eol) + lines + eol + rest
