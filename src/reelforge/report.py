"""Inbound insights.json contract and `reelforge report` tabular/JSON output."""

import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from .config import ConfigError, project
from .content import composed_in, creative_summary
from .texts import hook_text

FILE = "insights.json"
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
COLUMNS = (
    "post",
    "kind",
    "model",
    "published",
    "weekday",
    "hour",
    "reading",
    "hook",
    "outfit",
    "slides",
    "views",
    "reach",
    "saved",
    "shares",
    "interactions",
    "saved_pct",
    "shares_pct",
    "avg_watch_s",
    "skip_pct",
    "follows",
    "profile_visits",
    "reader_score",
    "reader_below",
)
RATE_COLUMNS = frozenset({"saved_pct", "shares_pct", "avg_watch_s"})
WHITESPACE_RUN = re.compile(r"[\t\r\n]+")


class ReportError(Exception):
    """Raised when a report checkpoint argument or insights.json file is invalid."""


def _is_positive_day(raw: object) -> bool:
    return isinstance(raw, str) and raw.isascii() and raw.isdigit() and int(raw) > 0


def parse_checkpoint(raw: str) -> int:
    """Parse a positive integer checkpoint day or raise `ReportError`."""
    if not _is_positive_day(raw):
        raise ReportError(
            f"«{raw}» is not a checkpoint: pass a positive integer day, such as 2, 7 or 28"
        )
    return int(raw)


def insights_files(content: Path) -> list[Path]:
    """Discover `insights.json` files across flat and state folders under `content`."""
    patterns = [f"*/{FILE}", *(f"{state}/*/{FILE}" for state in project().states)]
    seen: dict[Path, Path] = {}
    for pattern in patterns:
        for path in content.glob(pattern):
            seen.setdefault(path.resolve(), path)
    return sorted(seen.values())


def _load_insights(path: Path) -> dict[str, dict]:
    """Read and validate the top-level structure and reading day keys of `path`."""
    try:
        raw = path.read_text()
    except OSError as error:
        raise ReportError(f"{path}: cannot be read ({error.strerror or error})") from None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ReportError(
            f"{path}: not valid JSON ({error.msg}, line {error.lineno} column {error.colno})"
        ) from None
    if not isinstance(data, dict):
        raise ReportError(f"{path}: expected a JSON object keyed by published kind")
    for kind, entry in data.items():
        if not isinstance(entry, dict):
            raise ReportError(f"{path}: «{kind}» must be a JSON object")
        if not isinstance(entry.get("hook", ""), str):
            raise ReportError(f"{path}: «{kind}».hook must be a string")
        readings = entry.get("readings")
        if not isinstance(readings, dict):
            raise ReportError(f"{path}: «{kind}».readings must be a JSON object")
        for day, reading in readings.items():
            if not _is_positive_day(day):
                raise ReportError(
                    f"{path}: «{kind}».readings key «{day}» must be a positive integer day"
                )
            if not isinstance(reading, dict):
                raise ReportError(f"{path}: «{kind}».readings.{day} must be a JSON object")
            if not isinstance(reading.get("metrics"), dict):
                raise ReportError(f"{path}: «{kind}».readings.{day}.metrics must be a JSON object")
    return data


def _selected_reading(
    path: Path, kind: str, entry: dict, checkpoint: int | None
) -> tuple[str, datetime, dict] | None:
    """Select the requested or latest reading for `kind` and validate its timestamp and metrics."""
    readings: dict = entry["readings"]
    if not readings:
        return None
    day = str(checkpoint) if checkpoint is not None else max(readings, key=int)
    if day not in readings:
        return None
    published = entry.get("published")
    if not isinstance(published, str) or not published.strip():
        raise ReportError(f"{path}: «{kind}».published must be an ISO 8601 datetime string")
    try:
        dt = datetime.fromisoformat(published)
    except ValueError as error:
        raise ReportError(
            f"{path}: «{kind}».published «{published}» is not valid ISO 8601 ({error})"
        ) from None
    if dt.tzinfo is None:
        raise ReportError(
            f"{path}: «{kind}».published «{published}» must include a timezone offset"
        )
    return day, dt, readings[day]["metrics"]


def _compose_post(path: Path, post_id: str) -> tuple[dict, bool]:
    """Load composed post creative data from `path`'s folder, and whether it composed. A post
    the composition stops on (its texts break a rule of today's brand pack, such as a phrase it
    now avoids) still counts: its numbers are real, so its copy.json stands in for the composed
    post, with a one-line warning on stderr. An unreadable copy.json raises
    `ReportError`."""
    try:
        return composed_in(post_id, path.parent), True
    except (OSError, json.JSONDecodeError, ConfigError) as error:
        raise ReportError(f"{path}: cannot compose post «{post_id}» ({error})") from None
    except SystemExit as error:
        raw = str(error.code).strip() if error.code is not None else "invalid post"
        reason = "; ".join(line.strip() for line in raw.splitlines() if line.strip()).replace(
            ":; ", ": "
        )
        print(
            f"{path}: «{post_id}» does not compose ({reason}): reported from its copy.json",
            file=sys.stderr,
        )
        return json.loads((path.parent / "copy.json").read_text()), False


def _creative_without_copy(entry: dict) -> dict:
    """The creative fields of a post with no copy.json: only the hook the publishing app saved
    in the entry (the first line of the caption that went out), without its emoji."""
    return {
        "model": "",
        "hook": " ".join(hook_text(entry.get("hook", "")).split()),
        "outfit": "",
        "slides": [],
    }


def _number(path: Path, kind: str, day: str, metrics: dict, name: str) -> int | float | None:
    """Return numeric metric `name` (or None) and reject non-numeric values cleanly."""
    value = metrics.get(name)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ReportError(
            f"{path}: «{kind}».readings.{day}.metrics.{name} must be a number or null"
        )
    return value


def _build_row(
    path: Path, post_id: str, kind: str, day: str, dt: datetime, metrics: dict, creative: dict
) -> dict:
    """Join one selected reading with composed post creative fields and derived rates."""
    views = _number(path, kind, day, metrics, "views")
    reach = _number(path, kind, day, metrics, "reach")
    saved = _number(path, kind, day, metrics, "saved")
    shares = _number(path, kind, day, metrics, "shares")
    interactions = _number(path, kind, day, metrics, "total_interactions")
    watch = _number(path, kind, day, metrics, "ig_reels_avg_watch_time")
    skip_pct = _number(path, kind, day, metrics, "reels_skip_rate")
    follows = _number(path, kind, day, metrics, "follows")
    profile_visits = _number(path, kind, day, metrics, "profile_visits")
    return {
        "post": post_id,
        "kind": kind,
        "model": creative["model"],
        "published": dt.date().isoformat(),
        "weekday": WEEKDAYS[dt.weekday()],
        "hour": dt.strftime("%H:%M"),
        "reading": int(day),
        "hook": creative["hook"],
        "outfit": creative["outfit"],
        "slides": "-".join(creative["slides"]),
        "views": views,
        "reach": reach,
        "saved": saved,
        "shares": shares,
        "interactions": interactions,
        "saved_pct": round(100 * saved / reach, 1) if saved is not None and reach else None,
        "shares_pct": round(100 * shares / reach, 1) if shares is not None and reach else None,
        "avg_watch_s": round(watch / 1000, 1) if watch is not None else None,
        "skip_pct": skip_pct,
        "follows": follows,
        "profile_visits": profile_visits,
    }


def rows(content: Path, checkpoint: int | None = None) -> list[dict]:
    """Collect joined report rows from `insights.json` files under `content`, newest first."""
    collected: list[tuple[datetime, dict]] = []
    for path in insights_files(content):
        data = _load_insights(path)
        selected: list[tuple[str, str, datetime, dict]] = []
        for kind, entry in data.items():
            picked = _selected_reading(path, kind, entry, checkpoint)
            if picked is not None:
                day, dt, metrics = picked
                selected.append((kind, day, dt, metrics))
        if not selected:
            continue
        post_id = path.parent.name
        if (path.parent / "copy.json").exists():
            post, composed = _compose_post(path, post_id)
            # A copy.json that did not compose may lack what its model builds the carousel from.
            shared = creative_summary(post, carousel_optional=not composed)
        else:
            print(
                f"{path}: «{post_id}» has no copy.json (made outside the Engine): "
                "reported with the hook of insights.json and no creative choices",
                file=sys.stderr,
            )
            shared = None
        reader = _reader_test(path.parent)
        for kind, day, dt, metrics in selected:
            creative = shared or _creative_without_copy(data[kind])
            row = _build_row(path, post_id, kind, day, dt, metrics, creative)
            collected.append((dt.astimezone(UTC), row | reader))
    collected.sort(key=lambda item: (item[1]["post"], item[1]["kind"]))
    collected.sort(key=lambda item: item[0], reverse=True)
    return [row for _, row in collected]


def _reader_test(folder: Path) -> dict:
    """The simulated reader score of the post in `folder` and whether its text was picked below
    the threshold, from the `reader_test` of its publication.json; empty without one."""
    file = folder / "publication.json"
    try:
        found = json.loads(file.read_text()) if file.is_file() else None
    except json.JSONDecodeError:
        found = None
    data = found.get("reader_test") if isinstance(found, dict) else None
    if not isinstance(data, dict):
        return {"reader_score": None, "reader_below": None}
    return {"reader_score": data.get("score"), "reader_below": data.get("below_threshold")}


def _format_cell(column: str, value: object) -> str:
    if value is None:
        return ""
    if column in RATE_COLUMNS:
        return f"{value:.1f}"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if column == "hook":
        return WHITESPACE_RUN.sub(" ", str(value))
    return str(value)


def tsv(found: list[dict]) -> str:
    """Format report rows as a tab-separated table with English column headers."""
    lines = ["\t".join(COLUMNS)]
    for row in found:
        lines.append("\t".join(_format_cell(column, row.get(column)) for column in COLUMNS))
    return "\n".join(lines)


def format_json(found: list[dict]) -> str:
    """Format report rows as indented JSON."""
    return json.dumps(found, ensure_ascii=False, indent=2)
