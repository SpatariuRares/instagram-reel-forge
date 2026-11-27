"""Inbound insights.json contract and `reelforge report` tabular/JSON output."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from . import brand, brand_texts
from .config import ConfigError, project
from .content import composed
from .models import model_of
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
        readings = entry.get("readings")
        if not isinstance(readings, dict):
            raise ReportError(f"{path}: «{kind}».readings must be a JSON object")
        for day in readings:
            if not _is_positive_day(day):
                raise ReportError(
                    f"{path}: «{kind}».readings key «{day}» must be a positive integer day"
                )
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
    reading = readings[day]
    if not isinstance(reading, dict):
        raise ReportError(f"{path}: «{kind}».readings.{day} must be a JSON object")
    metrics = reading.get("metrics")
    if not isinstance(metrics, dict):
        raise ReportError(f"{path}: «{kind}».readings.{day}.metrics must be a JSON object")
    return day, dt, metrics


def _compose_post(path: Path, post_id: str, content: Path) -> dict:
    """Load composed post creative data for `post_id` or raise `ReportError` on I/O/JSON errors."""
    try:
        return composed(post_id, content)
    except (OSError, json.JSONDecodeError, ConfigError, brand_texts.BrandError) as error:
        raise ReportError(f"{path}: cannot compose post «{post_id}» ({error})") from None


def _build_row(
    post_id: str, kind: str, day: str, dt: datetime, metrics: dict, creative: dict
) -> dict:
    """Join one selected reading with composed post creative fields and derived rates."""
    views = metrics.get("views")
    reach = metrics.get("reach")
    saved = metrics.get("saved")
    shares = metrics.get("shares")
    watch = metrics.get("ig_reels_avg_watch_time")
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
        "slides": creative["slides"],
        "views": views,
        "reach": reach,
        "saved": saved,
        "shares": shares,
        "interactions": metrics.get("total_interactions"),
        "saved_pct": round(100 * saved / reach, 1) if saved is not None and reach else None,
        "shares_pct": round(100 * shares / reach, 1) if shares is not None and reach else None,
        "avg_watch_s": round(watch / 1000, 1) if watch is not None else None,
        "skip_pct": metrics.get("reels_skip_rate"),
        "follows": metrics.get("follows"),
        "profile_visits": metrics.get("profile_visits"),
    }


def rows(content: Path, checkpoint: int | None = None) -> list[dict]:
    """Collect joined report rows from `insights.json` files under `content`, newest first."""
    collected: list[tuple[datetime, dict]] = []
    presenter = brand.current().presenter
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
        post = _compose_post(path, post_id, content)
        model = model_of(post)
        creative = {
            "model": model.name,
            "hook": post.get("hook_text") or hook_text(post.get("hook", "")),
            "outfit": post.get("outfit") or (presenter.base_outfit if presenter else None),
            "slides": "-".join(slide["kind"] for slide in model.carousel(post)),
        }
        for kind, day, dt, metrics in selected:
            instant = dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
            collected.append((instant, _build_row(post_id, kind, day, dt, metrics, creative)))
    collected.sort(key=lambda item: (item[1]["post"], item[1]["kind"]))
    collected.sort(key=lambda item: item[0], reverse=True)
    return [row for _, row in collected]


def _format_cell(column: str, value: object) -> str:
    if value is None:
        return ""
    if column in RATE_COLUMNS:
        return f"{value:.1f}"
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
