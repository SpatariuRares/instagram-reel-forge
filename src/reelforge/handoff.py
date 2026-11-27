"""Outbound Handoff contract (`handoff.json`, `handoff_version: 1`) written on every render so an
external publishing app can consume rendered media and metadata without importing Engine code."""

import json
import re
from pathlib import Path

from . import brand, config
from .models import ENGINE, Model, model_of
from .rules import cover_ms
from .texts import hook_text

HANDOFF_VERSION = 1
FILE = "handoff.json"
SLIDE_FILE = re.compile(r"^post-(\d+)\.jpg$")
_ENGINE_MODELS = tuple(model.name for model in ENGINE.values())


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
