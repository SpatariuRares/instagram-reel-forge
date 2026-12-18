"""The local record of a post already published by hand (`reelforge record`): its permalink,
date, account and formats in `publication.json`, beside copy.json, with the post folder moved to
the published state. Everything is local: no network, no commit or push, no Instagram call (the
publishing stays outside the Engine, docs/adr/0002). Every file of the post folder moves with it.

    {"url": "https://www.instagram.com/p/EXAMPLE/", "date": "2026-12-16",
     "account": "my.page", "formats": ["carousel"],
     "reader_test": {"variant": "05", "revision": "…", "below_threshold": true,
                     "reason": "the new cover", "by": "spati", "score": 8,
                     "scores": {"dev": 8}, "thresholds": {"dev": 8}, "simulated": true}}

`reader_test` is there only when a variant of the reader test was picked (choice.json in
<renders>/<post>/variants/, reader_test.py): the variant, the revision of its text and the
decision, so the analysis can set the simulated scores beside the real metrics. A choice.json of
an earlier engine gives the variant and the revision alone. It is written with the first record
and never compared: recording the same publication again leaves the file as it is.

The data is checked before anything moves. Recording the same data again does nothing; other data
for a post already recorded, or a permalink recorded for another post, stops with the reason and
leaves the original as it was."""

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import post_formats, reader_test
from .config import project
from .facts import post_id_problem

FILE = "publication.json"
# A post or a reel on Instagram, with or without www, slash or query: the canonical form is
# https://www.instagram.com/<p|reel>/<code>/.
PERMALINK = re.compile(
    r"https://(?:www\.)?instagram\.com/(p|reel|reels|tv)/([A-Za-z0-9_-]+)/?(?:[?#].*)?",
    re.ASCII,
)
DAY = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
ACCOUNT = re.compile(r"[A-Za-z0-9._]{1,30}", re.ASCII)


class PublicationError(Exception):
    """The record cannot be made: the message says why, and nothing was moved or written."""


@dataclass(frozen=True)
class Recorded:
    """The folder of the post after `record`, its publication and whether anything changed."""

    folder: Path
    publication: dict
    done: bool

    def note(self, name: str) -> str:
        state = self.folder.parent.name
        if not self.done:
            return f"{name}: already recorded in {state}/, nothing to do"
        data = self.publication
        return (
            f"{name}: recorded in {state}/ ({data['url']}, {data['date']}, {data['account']}, "
            f"{', '.join(data['formats'])})"
        )


def canonical(url: str) -> str:
    """The canonical permalink of `url`, or PublicationError."""
    match = PERMALINK.fullmatch(url.strip())
    if not match:
        raise PublicationError(
            f"«{url}» is not the permalink of an Instagram post or reel "
            "(https://www.instagram.com/p/<code>/)"
        )
    kind = "reel" if match[1] in ("reel", "reels") else match[1]
    return f"https://www.instagram.com/{kind}/{match[2]}/"


def day_of(text: str) -> str:
    """`text` as an ISO date, YYYY-MM-DD, or PublicationError."""
    try:
        if not DAY.fullmatch(text):
            raise ValueError
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise PublicationError(f"«{text}» is not a date as YYYY-MM-DD") from None


def account_of(given: str | None) -> str:
    """The account given, or page.account, without a leading @; PublicationError without."""
    account = given if given is not None else project().account
    if account is None:
        raise PublicationError(
            "no account: give --account=<handle> or set page.account in reelforge.toml"
        )
    account = account.strip().removeprefix("@")
    if not ACCOUNT.fullmatch(account):
        raise PublicationError(f"«{account}» is not an Instagram account")
    return account


def read(folder: Path) -> dict | None:
    """The publication.json of the post in `folder`, None without."""
    file = folder / FILE
    return json.loads(file.read_text()) if file.is_file() else None


def describe(data: dict) -> str:
    return f"{data.get('url')} on {data.get('date')} by {data.get('account')}"


def reader_summary(name: str, out: Path) -> dict | None:
    """The reader test of post `name` for its publication record, from the choice.json in `out`,
    None without one."""
    file = reader_test.variants_folder(name, out) / reader_test.CHOICE
    if not file.is_file():
        return None
    try:
        choice = json.loads(file.read_text())
    except json.JSONDecodeError as error:
        raise PublicationError(f"{file} is not JSON ({error}): nothing was recorded") from None
    if not isinstance(choice, dict):
        raise PublicationError(f"{file} is not a JSON object: nothing was recorded")
    decision = choice.get("decision")
    decision = decision if isinstance(decision, dict) else {}
    below = decision.get("below_threshold")
    if below is None and isinstance(decision.get("finalist"), bool):
        # A decision written by hand before the engine kept one: `finalist: false`.
        below = not decision["finalist"]
    return {
        "variant": choice.get("variant"),
        "revision": choice.get("revision") or reader_test.revision(choice.get("read", {})),
        "below_threshold": below,
        "reason": decision.get("reason"),
        "by": decision.get("by"),
        "score": decision.get("score"),
        "scores": decision.get("scores"),
        "thresholds": decision.get("thresholds"),
        "simulated": True,
    }


def record(
    name: str,
    url: str,
    day: str,
    *,
    account: str | None = None,
    formats: list[str] | None = None,
    content: Path | None = None,
    out: Path | None = None,
) -> Recorded:
    """Records the post `name` (in `content`, the project's without) as published at `url` on
    `day`, by `account` (page.account without) in `formats` (those of the post without), with its
    reader test when a variant was picked (in `out`, the project's renders without), and moves
    its folder to the published state. Stops with PublicationError before moving anything."""
    config = project()
    content = config.content if content is None else content
    out = config.renders if out is None else out
    if problem := post_id_problem(name):
        raise PublicationError(problem)
    found = [state for state in config.states if (content / state / name).is_dir()]
    if not found:
        raise PublicationError(f"not in any state of {content} ({', '.join(config.states)})")
    if len(found) > 1:
        folders = ", ".join(str(content / state / name) for state in found)
        raise PublicationError(f"in more than one state ({folders}): keep a single folder")
    folder = content / found[0] / name
    try:
        chosen = (
            post_formats.of_folder(folder)
            if formats is None
            else post_formats.of({post_formats.FIELD: formats})
        )
    except post_formats.FormatsError as error:
        raise PublicationError(str(error).replace("formats in copy.json", "formats")) from None
    except (OSError, json.JSONDecodeError) as error:
        raise PublicationError(f"{folder / 'copy.json'}: {error}") from None
    data = {
        "url": canonical(url),
        "date": day_of(day),
        "account": account_of(account),
        "formats": list(chosen),
    }
    existing = read(folder)
    if existing is not None:
        existing = {key: value for key, value in existing.items() if key != "reader_test"}
    if existing is not None and existing != data:
        raise PublicationError(
            f"already recorded as {describe(existing)}, not as {describe(data)}: {FILE} is kept "
            "unchanged"
        )
    published = content / config.published
    for other in sorted(published.glob(f"*/{FILE}")):
        if other.parent.name != name and (read(other.parent) or {}).get("url") == data["url"]:
            raise PublicationError(f"{data['url']} is already recorded for {other.parent.name}")
    target = published / name
    if existing is not None and folder == target:
        return Recorded(folder, data, done=False)
    written = existing is None
    if written:
        if summary := reader_summary(name, out):
            data["reader_test"] = summary
        draft = folder / f".{FILE}.tmp"
        draft.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        draft.replace(folder / FILE)
    if folder == target:
        return Recorded(folder, data, done=True)
    try:
        published.mkdir(exist_ok=True)
        moved = folder.rename(target)
    except OSError as error:
        if written:
            (folder / FILE).unlink(missing_ok=True)
        raise PublicationError(f"cannot move {folder} to {target} ({error})") from None
    return Recorded(moved, data, done=True)
