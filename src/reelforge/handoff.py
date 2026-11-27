"""Outbound Handoff contract (`handoff.json`, `handoff_version: 1`) written on every render so an
external publishing app can consume rendered media and metadata without importing Engine code."""

import json
import re
from collections.abc import Sequence
from pathlib import Path

from . import brand, config, facts
from .content import composed
from .models import ENGINE, Model, model_of
from .rules import cover_ms
from .texts import hook_text

HANDOFF_VERSION = 1
FILE = "handoff.json"
SLIDE_FILE = re.compile(r"^post-(\d+)\.jpg$")
_ENGINE_MODELS = tuple(model.name for model in ENGINE.values())
_CANONICAL_STATES = ("drafts", "approved", "published")


class HandoffError(Exception):
    """Raised when a post's Handoff contract cannot be resolved or validated."""


def slide_files(folder: Path) -> list[Path]:
    """Carousel JPEG files (`post-N.jpg`) in `folder`, sorted numerically by slide number."""
    if not folder.is_dir():
        return []
    found: list[tuple[int, Path]] = []
    for path in folder.iterdir():
        if path.is_file() and (match := SLIDE_FILE.match(path.name)):
            found.append((int(match[1]), path))
    found.sort(key=lambda item: item[0])
    return [path for _, path in found]


def slide_kinds(post: dict, model: Model) -> list[str]:
    """Ordered block names of the carousel slides, guarded for minimal stubbed `post` dicts."""
    if "slides" not in post and model.name not in _ENGINE_MODELS:
        return []
    return [slide["kind"] for slide in model.carousel(post)]


def outfit_of(post: dict) -> str | None:
    """Outfit name for `post`, falling back to the presenter's base outfit or None."""
    if outfit := post.get("outfit"):
        return outfit
    presenter = brand.current().presenter
    return presenter.base_outfit if presenter else None


def _first_scene_seconds(post: dict, model: Model) -> float | None:
    """Duration in seconds of the reel's first scene, or None for minimal stubbed `post` dicts."""
    try:
        return float(model.first_scene(post))
    except KeyError, IndexError:
        return None


def build(cf: str, post: dict, out_folder: Path) -> dict:
    """Build the `handoff_version: 1` dictionary from `post` and rendered pieces in `out_folder`."""
    model = model_of(post)
    caption_path = out_folder / "caption.txt"
    has_caption = caption_path.is_file()
    caption = (
        caption_path.read_text().strip() if has_caption else str(post.get("caption") or "").strip()
    )
    reel_path = out_folder / "reel.mp4"
    reel = None
    if reel_path.is_file():
        first_scene_s = _first_scene_seconds(post, model)
        reel = {
            "file": str(reel_path.resolve()),
            "cover_ms": cover_ms(first_scene_s) if first_scene_s is not None else None,
            "first_scene_seconds": first_scene_s,
        }
    slides = slide_files(out_folder)
    return {
        "handoff_version": HANDOFF_VERSION,
        "post": cf,
        "name": post.get("name") or cf,
        "model": model.name,
        "language": config.project().language,
        "caption": caption,
        "caption_file": str(caption_path.resolve()) if has_caption else None,
        "reel": reel,
        "carousel": {"files": [str(path.resolve()) for path in slides]} if slides else None,
        "creative": {
            "hook": post.get("hook_text") or hook_text(str(post.get("hook") or "")),
            "outfit": outfit_of(post),
            "slides": slide_kinds(post, model),
        },
    }


def write(cf: str, post: dict, out_folder: Path) -> Path:
    """Write `handoff.json` in `out_folder` and return its path."""
    payload = build(cf, post, out_folder)
    out_folder.mkdir(parents=True, exist_ok=True)
    target = out_folder / FILE
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return target


def locate(cf: str, content: Path) -> tuple[str | None, Path]:
    """Resolve the canonical state and folder of post `cf` inside `content`."""
    if problem := facts.post_id_problem(cf):
        raise HandoffError(problem)
    found = [
        (canonical, folder)
        for canonical, state_dir in zip(_CANONICAL_STATES, config.project().states, strict=True)
        if (folder := content / state_dir / cf).is_dir()
    ]
    if len(found) > 1:
        folders = ", ".join(str(folder) for _, folder in found)
        raise HandoffError(f"{cf}: in more than one state ({folders})")
    if len(found) == 1:
        state, folder = found[0]
    elif (folder := content / cf).is_dir():
        state = None
    else:
        raise HandoffError(f"{cf}: not found in {content}")
    if not (folder / "copy.json").is_file():
        raise HandoffError(f"{cf}: copy.json is missing in {folder}")
    return state, folder


def missing_pieces(out_folder: Path, formats: Sequence[str]) -> list[str]:
    """Return missing rendered pieces (`reel`, `carousel`, `caption`) for `formats`."""
    missing: list[str] = []
    if "reel" in formats and not (out_folder / "reel.mp4").is_file():
        missing.append("reel")
    if ("carousel" in formats or "image" in formats) and not slide_files(out_folder):
        missing.append("carousel")
    if not (out_folder / "caption.txt").is_file():
        missing.append("caption")
    return missing


def inspect(cf: str, content: Path, out: Path) -> dict:
    """Build the live Handoff contract for post `cf` with state and readiness."""
    state, folder = locate(cf, content)
    try:
        post = composed(cf, content)
    except (OSError, json.JSONDecodeError) as error:
        raise HandoffError(f"{folder / 'copy.json'}: {error}") from None
    payload = build(cf, post, out / cf)
    missing = missing_pieces(out / cf, config.project().formats)
    return payload | {"state": state, "ready": not missing, "missing": missing}


def text(item: dict) -> str:
    """Concise human-readable summary of one post's live Handoff contract."""
    readiness = "yes" if item["ready"] else f"no (missing {', '.join(item['missing'])})"
    lines = [
        f"post: {item['post']}",
        f"name: {item['name']}",
        f"state: {item['state'] or 'none'}",
        f"model: {item['model']}, in {item['language']}",
        f"ready: {readiness}",
    ]
    if item["reel"]:
        lines.append(f"reel: {item['reel']['file']}")
    if item["carousel"]:
        count = len(item["carousel"]["files"])
        lines.append(f"carousel: {count} {'slide' if count == 1 else 'slides'}")
    if item["caption_file"]:
        lines.append(f"caption: {item['caption_file']}")
    if item["creative"]["hook"]:
        lines.append(f"hook: {item['creative']['hook']}")
    return "\n".join(lines)


def approved(content: Path, out: Path) -> list[dict]:
    """Return live Handoff contracts for every approved post in `content`, sorted by folder name."""
    folder = content / config.project().approved
    if not folder.is_dir():
        return []
    posts = sorted(
        (copy_file.parent for copy_file in folder.glob("*/copy.json") if copy_file.is_file()),
        key=lambda post_dir: post_dir.name,
    )
    return [inspect(post_dir.name, content, out) for post_dir in posts]


def approved_text(items: list[dict]) -> str:
    """Concise human-readable summary of approved posts."""
    if not items:
        return "no approved posts"
    lines = []
    for item in items:
        status = "ready" if item["ready"] else f"not ready (missing {', '.join(item['missing'])})"
        lines.append(f"{item['post']}: {item['name']} ({item['model']}), {status}")
    return "\n".join(lines)
