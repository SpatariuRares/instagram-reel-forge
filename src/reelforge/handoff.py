"""Outbound Handoff contract (`handoff.json`, `handoff_version: 1`) written on every render so an
external publishing app can consume rendered media and metadata without importing Engine code."""

import json
import re
from collections.abc import Collection, Sequence
from pathlib import Path

from . import compose, config, facts, plans, post_formats, publication, series
from .content import composed, creative_summary
from .models import model_of
from .rules import cover_ms

HANDOFF_VERSION = 1
FILE = "handoff.json"
# A slide of the carousel: a JPEG or, for an animated one, an MP4.
SLIDE_FILE = re.compile(r"^post-(\d+)\.(jpg|mp4)$")


class HandoffError(Exception):
    """Raised when a post's Handoff contract cannot be resolved or validated."""


def slide_files(folder: Path) -> list[Path]:
    """Carousel slide files (`post-N.jpg`, or `post-N.mp4` for an animated slide) in `folder`,
    sorted numerically by slide number."""
    if not folder.is_dir():
        return []
    found: list[tuple[int, Path]] = []
    for path in folder.iterdir():
        if path.is_file() and (match := SLIDE_FILE.match(path.name)):
            found.append((int(match[1]), path))
    found.sort(key=lambda item: item[0])
    return [path for _, path in found]


def slide_path(folder: Path, number: int) -> Path:
    """The file of slide `number` in `folder`: its MP4 if the slide is animated, else its JPEG
    (which may not exist yet)."""
    video = folder / f"post-{number}.mp4"
    return video if video.is_file() else folder / f"post-{number}.jpg"


def _first_scene_seconds(
    cf: str, post: dict, content: Path, reel: compose.ReelPlan | None
) -> float | None:
    """How long the first scene of the reel Scene Plan lasts, in seconds (with the Voiceover, as
    the Renderer got it): the plan `render` built, or one built here when none is handed (a
    render of other pieces, `handoff`). None when the plan built here cannot be: a minimal
    stubbed `post` dict, or a Voiceover or presenter track that would stop `prepare` (a render
    of other pieces does not stop on the reel)."""
    if reel is None:
        try:
            reel = plans.of(cf, post, content, [plans.REEL]).reel
        except KeyError, IndexError, SystemExit:
            return None
    return float(reel.scenes[0].seconds) if reel and reel.scenes else None


def build(
    cf: str,
    post: dict,
    content: Path,
    out_folder: Path,
    *,
    formats: Collection[str] | None = None,
    reel: compose.ReelPlan | None = None,
) -> dict:
    """Build the `handoff_version: 1` dictionary from `post` (its folder in `content`) and the
    rendered pieces in `out_folder`; the cover timing from the reel Scene Plan `reel`, if handed.
    `series`, the post's editorial series, is there only when copy.json names one."""
    model = model_of(post)
    named = series.of(post)
    project = config.project()
    if formats is None:
        formats = post_formats.of(post)
    # An explicit image variant can have valid copy without the carousel's required fields.
    carousel_optional = model.image is not None and "image" in formats and "carousel" not in formats
    summary = creative_summary(post, model, carousel_optional=carousel_optional)
    caption_path = out_folder / "caption.txt"
    has_caption = caption_path.is_file()
    caption = (
        caption_path.read_text().strip() if has_caption else str(post.get("caption") or "").strip()
    )
    reel_path = out_folder / "reel.mp4"
    rendered = None
    if reel_path.is_file():
        if model.cover is not None:
            # A montage picks the moment of its cover (`cover_at`): its first scene is the one
            # that puts the cover there (Model.first_scene).
            first_scene_s = model.first_scene(post)
            cover = round(model.cover(post) * 1000)
        else:
            first_scene_s = _first_scene_seconds(cf, post, content, reel)
            cover = cover_ms(first_scene_s) if first_scene_s is not None else None
        rendered = {
            "file": str(reel_path.resolve()),
            "cover_ms": cover,
            "first_scene_seconds": first_scene_s,
        }
    slides = slide_files(out_folder)
    image_path = out_folder / "image.jpg"
    return {
        "handoff_version": HANDOFF_VERSION,
        "post": cf,
        "name": post.get("name") or cf,
        "model": summary["model"],
        **({"series": named} if named is not None else {}),
        "language": project.language,
        "caption": caption,
        "caption_file": str(caption_path.resolve()) if has_caption else None,
        "reel": rendered,
        "carousel": {"files": [str(path.resolve()) for path in slides]} if slides else None,
        "image": {"file": str(image_path.resolve())} if image_path.is_file() else None,
        "creative": {
            "hook": summary["hook"],
            "outfit": summary["outfit"],
            "slides": summary["slides"],
        },
    }


def write(
    cf: str,
    post: dict,
    content: Path,
    out_folder: Path,
    *,
    formats: Collection[str] | None = None,
    reel: compose.ReelPlan | None = None,
) -> Path:
    """Write `handoff.json` in `out_folder` and return its path; `reel` is the reel Scene Plan
    `render` built, if it built one."""
    payload = build(cf, post, content, out_folder, formats=formats, reel=reel)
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
        for canonical, state_dir in zip(config.STATES, config.project().states, strict=True)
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


def carousel_problems(out_folder: Path, count: int) -> list[str]:
    """Why the slides in `out_folder` are not the carousel of a post of `count` slides (0: a
    count the model cannot give, then any slide will do), slide by slide: a missing or empty
    slide, and a file of an older render beyond the slides of the post, which a tool loading
    every post-N.jpg would publish."""
    found: dict[int, Path] = {}
    problems: list[str] = []
    for path in slide_files(out_folder):
        number = int(SLIDE_FILE.match(path.name)[1])
        if number in found:
            problems.append(
                f"carousel: slide {number} is both post-{number}.jpg and post-{number}.mp4: "
                "render the carousel again"
            )
        found[number] = path
    if not found:
        return [f"carousel: no slides in {out_folder.resolve()}"]
    for number in range(1, count + 1):
        path = slide_path(out_folder, number).resolve()
        if number not in found:
            problems.append(f"carousel: slide {number} is missing ({path})")
        elif not path.stat().st_size:
            problems.append(f"carousel: slide {number} is empty ({path})")
    for number, path in sorted(found.items()):
        if count and not 1 <= number <= count:
            problems.append(
                f"carousel: {path.name} is not one of the {count} slides of the post: render "
                "the carousel again"
            )
        elif not count and not path.stat().st_size:
            problems.append(f"carousel: slide {number} is empty ({path.resolve()})")
    return problems


def missing_pieces(
    out_folder: Path, formats: Sequence[str], slides: int | None = None
) -> list[str]:
    """Return the missing configured media and caption, which is always required. With the
    number of `slides` of the post, the carousel also needs each of them (carousel_problems)."""
    missing: list[str] = []
    if "reel" in formats and not (out_folder / "reel.mp4").is_file():
        missing.append("reel")
    if "carousel" in formats and (
        not slide_files(out_folder) if slides is None else carousel_problems(out_folder, slides)
    ):
        missing.append("carousel")
    if "image" in formats and not (out_folder / "image.jpg").is_file():
        missing.append("image")
    if not (out_folder / "caption.txt").is_file():
        missing.append("caption")
    return missing


def inspect(cf: str, content: Path, out: Path) -> dict:
    """Build the live Handoff contract for post `cf` with state and readiness: the formats of
    the post (post_formats), the pieces it misses and, slide by slide, why its carousel is not
    complete. The state (the folder of the post) and the readiness (the files in `out`) are
    separate: a published post stays published without its local files."""
    state, folder = locate(cf, content)
    try:
        post = composed(cf, content)
        formats = post_formats.of_folder(folder)
        series.of(post)
        published = publication.read(folder)
    except (OSError, json.JSONDecodeError) as error:
        raise HandoffError(f"{folder / 'copy.json'}: {error}") from None
    except (post_formats.FormatsError, series.SeriesError) as error:
        raise HandoffError(f"{cf}: {error}") from None
    payload = build(cf, post, content, out / cf, formats=formats)
    slides = len(payload["creative"]["slides"])
    missing = missing_pieces(out / cf, formats, slides)
    problems = carousel_problems(out / cf, slides) if "carousel" in missing else []
    return payload | {
        "state": state,
        "formats": list(formats),
        "ready": not missing,
        "missing": missing,
        "problems": problems,
        "publication": published,
    }


def text(item: dict) -> str:
    """Concise human-readable summary of one post's live Handoff contract."""
    readiness = "yes" if item["ready"] else f"no (missing {', '.join(item['missing'])})"
    lines = [
        f"post: {item['post']}",
        f"name: {item['name']}",
        f"state: {item['state'] or 'none'}",
        f"model: {item['model']}, in {item['language']}",
        *([f"series: {item['series']}"] if item.get("series") else []),
        f"formats: {', '.join(item['formats'])}",
        f"ready: {readiness}",
        *item["problems"],
    ]
    if item.get("publication"):
        lines.append(f"published: {publication.describe(item['publication'])}")
    if item["reel"]:
        lines.append(f"reel: {item['reel']['file']}")
    if item["carousel"]:
        count = len(item["carousel"]["files"])
        lines.append(f"carousel: {count} {'slide' if count == 1 else 'slides'}")
    if item["image"]:
        lines.append(f"image: {item['image']['file']}")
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
