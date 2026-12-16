"""The facts of a post: facts.json from the source of its post type (reelforge.toml).

The source is a command of the project: the engine runs it from the project root with the post
identifier appended, reads the facts as JSON on stdout and checks their **core**: `name`,
`research[]` of `{fact, url}` (the sources a post may cite), the optional `inspiration[]` of
`{url, author, title}` (references used only as inspiration, never cited: rules.py keeps them
out of the caption and of the slide sources), and the optional `site`, `photos[]` (URLs) and the
Instagram profile (`instagram`, `instagram_site` of `{handle, url}`). The extra fields read by the
blocks and the models of the brand pack are declared by the brand pack, with their type
(`[facts]` of brand.toml, brand.py): if present, the engine checks those too. Those nobody
declares pass unchecked. A type without a source starts with empty facts.

What the research adds by hand (`research`, `instagram_site`) is kept from a previous facts.json.
A new post starts among the drafts; one already written is rewritten in the folder of its state.
If the command fails, the JSON is broken or a core field is missing, `FactsError` and no file
written.
"""

import json
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from .config import Config

FILE = "facts.json"
# The fields the research writes by hand in facts.json: a source that rewrites the facts keeps
# them.
KEPT = ("research", "inspiration", "instagram_site")
# How long the source may take, in seconds: one may ask an API.
TIMEOUT = 300
# A safe identifier as a folder name and as an argument: letters, digits, «.», «_» and «-», with
# no «/», not starting with a dot («.», «..», hidden files) or a dash (an option).
POST_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


class FactsError(Exception):
    """The facts cannot be written: the message says why, and nothing was written."""


# The types of the extra fields a brand pack can declare, and what they mean.
FIELD_TYPES = {
    "string": "a string or null",
    "strings": "a list of strings",
    "boolean": "true or false",
    "points": "a list of points [x, y]",
    "mapping": "a table of strings (or null)",
}
# The core fields: a brand pack does not declare them again.
CORE = ("name", "research", "inspiration", "site", "photos", "instagram", "instagram_site")


def write(
    config: Config,
    post_type: str,
    post_id: str,
    fields: Mapping[str, str] = MappingProxyType({}),
) -> Path:
    """Writes the facts.json of the post `post_id` of type `post_type` and returns its path; the
    extra fields declared by the brand pack (`fields`, name and type) are checked with the
    core."""
    if problem := post_id_problem(post_id):
        raise FactsError(problem)
    declared = config.post_types.get(post_type)
    if declared is None:
        names = ", ".join(config.post_types) or "none"
        raise FactsError(
            f"«{post_type}» is not a post type of {config.root / 'reelforge.toml'} "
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
    """Why `post_id` is not a safe post identifier (POST_ID), or None if it is: approve and
    mark-published (states.py) check it too before touching a folder."""
    if POST_ID.fullmatch(post_id):
        return None
    return (
        f"«{post_id}» is not a post identifier: it needs a folder name of letters, digits, «.», "
        "«_» and «-», starting with a letter or a digit"
    )


def _folder(config: Config, post_id: str) -> Path:
    """The folder of the post, inside the folder of its state; a new post among the drafts."""
    for state in config.states:
        if (folder := config.content / state / post_id).is_dir():
            return folder
    return config.content / config.drafts / post_id


def _from_source(
    command: tuple[str, ...], post_type: str, post_id: str, root: Path, fields: Mapping[str, str]
) -> dict:
    """The facts written by the source, with the core checked."""
    source = f"the facts source of «{post_type}»"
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
        raise FactsError(f"{source} does not start: {shown} ({error})") from error
    except subprocess.TimeoutExpired as error:
        raise FactsError(f"{source} did not finish in {TIMEOUT} s: {shown}") from error
    if done.returncode != 0:
        said = done.stderr.strip() or f"exit {done.returncode}, without a message"
        raise FactsError(f"{source} stopped ({shown}):\n{said}")
    try:
        facts = json.loads(done.stdout)
    except json.JSONDecodeError as error:
        raise FactsError(f"{source} does not write valid JSON ({error})") from error
    if not isinstance(facts, dict):
        raise FactsError(f"{source} does not write a JSON object")
    if problem := core_problem(facts) or field_problem(facts, fields):
        raise FactsError(f"the facts written by the source of «{post_type}» are wrong: {problem}")
    return facts


def core_problem(facts: dict) -> str | None:
    """What is wrong in the core of the facts, with the field; None if it holds."""

    def text(value: object) -> bool:
        return isinstance(value, str) and bool(value.strip())

    if not text(facts.get("name")):
        return "name is missing, the name, a non-empty string"
    research = facts.get("research")
    if not isinstance(research, list):
        return "research is missing, the list of facts with their source (even empty)"
    for n, found in enumerate(research):
        for key in ("fact", "url"):
            if not isinstance(found, dict) or not text(found.get(key)):
                return f"research[{n}].{key} is missing or not a string"
    inspiration = facts.get("inspiration", [])
    if not isinstance(inspiration, list):
        return "inspiration is a list of references with their url (never cited)"
    for n, found in enumerate(inspiration):
        if not isinstance(found, dict) or not text(found.get("url")):
            return f"inspiration[{n}].url is missing or not a string"
    if "site" in facts and not text(facts["site"]):
        return "site is the address of the website, a string"
    photos = facts.get("photos", [])
    if not isinstance(photos, list) or not all(text(photo) for photo in photos):
        return "photos is a list of URLs"
    if facts.get("instagram") is not None and not text(facts["instagram"]):
        return "instagram is the Instagram profile, a string or null"
    if "instagram_site" in facts:
        profile = facts["instagram_site"]
        for key in ("handle", "url"):
            if not isinstance(profile, dict) or not text(profile.get(key)):
                return f"instagram_site.{key} is missing or not a string"
    return None


def field_problem(facts: dict, fields: Mapping[str, str]) -> str | None:
    """What is wrong in the extra fields declared by the brand pack (`fields`, name and type),
    with the field; None if it holds. A declared field that is missing is fine: every post type
    has its own."""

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
            return f"{name} is {FIELD_TYPES[kind]}, as the brand pack declares it"
    return None
