"""From copy.json to one project per format in out/<cf>/ (fill), then the reel as MP4, the
carousel slides and standalone image as JPEG (an animated slide of the carousel as MP4), and the
caption (render). The Engine hands Scene
Plans to the Renderer, which writes the projects, checks them, renders the video and captures
the stills. The level and motion checks on the MP4 are reel_checks.py, which reads it through
the media probe. Sync previews the models from examples.
"""

import hashlib
import json
import math
import shutil
import sys
from collections.abc import Callable, Collection
from dataclasses import replace
from pathlib import Path

from . import (
    assets_check,
    brand,
    checks,
    compose,
    delivery,
    handoff,
    media_probe,
    paths,
    plans,
    post_formats,
    reader_test,
    reel_checks,
    renderer,
)
from .assets import music
from .config import project
from .content import composed
from .media_probe import MediaProbe
from .models import Model, all_models
from .paths import PREVIEW

# The formats of a post, one project each.
CAROUSEL, REEL, IMAGE = plans.CAROUSEL, plans.REEL, plans.IMAGE
# `render <cf> <piece>` redoes one format or the caption; the legacy aliases still work.
CAPTION = "caption"
PARTS = {
    "reel": REEL,
    "carousel": CAROUSEL,
    "image": IMAGE,
    "caption": CAPTION,
    "carosello": CAROUSEL,
    "immagine": IMAGE,
    "didascalia": CAPTION,
}
# Where `reelforge sync` writes the preview of the models, inside the renders folder.
PREVIEW_FOLDER = "preview"


def _folders(content: Path | None, out: Path | None) -> tuple[Path, Path]:
    """The chosen content and renders or, without, the project's."""
    return (
        paths.CONTENT if content is None else content,
        paths.OUT if out is None else out,
    )


def prepare(
    cf: str,
    content: Path | None = None,
    out: Path | None = None,
    *,
    formats: Collection[str] | None = None,
    music: Callable[[float], str | None] | None = None,
) -> None:
    """Prepare the selected formats in out/<cf>/<format>/, defaulting to those of the post
    (post_formats: `formats` of copy.json, or page.formats without it).
    A trial post reads and writes everything in examples/<name>/. Without folders, use the
    project's (reelforge.toml). The Renderer writes each project from its Scene Plan, after
    the assets of the post are in it. `music` finds the source of the music of the reel for its
    length (plans.of); without it, the brand pack's (scored)."""
    content, out = _folders(content, out)
    post = composed(cf, content)
    try:
        reader_test.guard(cf, content, out)
    except reader_test.ReaderTestError as error:
        sys.exit(str(error))
    if formats is None:
        formats = post_formats.required(cf, content)
    if CAROUSEL in formats:
        assets_check.required(cf, post, content)

    # Before anything is written: a voiceover or a pose that does not fit stops here.
    planned = plans.of(cf, post, content, formats, music=music or scored(cf), out=out)
    project_renderer = renderer.current()
    for format, plan in (
        (CAROUSEL, planned.carousel),
        (REEL, planned.reel),
        (IMAGE, planned.image),
    ):
        if plan is None:
            continue
        project = out / cf / format
        project.mkdir(parents=True, exist_ok=True)
        # The Renderer stages the sources of the plan in its own layout.
        if format == CAROUSEL:
            project_renderer.carousel(project, post, plan)
        elif format == IMAGE:
            project_renderer.image(project, post, plan)
        else:
            project_renderer.reel(project, post, plan)
        print(project)


def scored(cf: str) -> Callable[[float], str | None]:
    """The source of the music of a reel of post `cf` that lasts that many seconds, from the brand
    pack (assets.music)."""

    def source(seconds: float) -> str | None:
        track = music(cf, math.ceil(seconds))
        return str(track) if track else None

    return source


def examples_of(model: Model) -> Path:
    """The folder with the example post of `model`, in <folder>/<model>/: the brand pack's
    (`[models].examples`) if it has one, otherwise the engine's (reelforge/examples/)."""
    folder = brand.current().examples
    if folder and (folder / model.name).is_dir():
        return folder
    return PREVIEW


def preview() -> None:
    """Build one example per model in out/preview/<model>/ in the configured formats,
    to open with `npx hyperframes preview`."""
    for model in all_models():
        prepare(model.name, examples_of(model), paths.OUT / PREVIEW_FOLDER)


def clear_slides(folder: Path) -> None:
    """Removes the slides of the previous render: if the post has fewer, the extra ones would
    stay, and a tool that loads every post-N.jpg of the folder would pick them up. The animated
    ones (post-N.mp4) go too."""
    for pattern in ("post-*.jpg", "post-*.mp4"):
        for slide in folder.glob(pattern):
            slide.unlink()


def render(
    cf: str,
    content: Path | None = None,
    out: Path | None = None,
    parts: Collection[str] | None = None,
    probe: MediaProbe | None = None,
) -> None:
    """Render the requested pieces, defaulting to the formats of the post (post_formats) plus
    the caption, and refresh
    Handoff. Files from other pieces of the previous render stay. The probe reads the reel for
    its checks, ffprobe and ffmpeg by default."""
    content, out = _folders(content, out)
    post = composed(cf, content)
    if parts is None:
        parts = (*post_formats.required(cf, content), CAPTION)
    folder = out / cf
    # The slides, the image and the audio facts of the reel from the plans `prepare` handed the
    # Renderer.
    selected = [f for f in (CAROUSEL, REEL, IMAGE) if f in parts]
    planned = plans.of(cf, post, content, selected, music=scored(cf), out=out)
    for format in (f for f in (CAROUSEL, REEL, IMAGE) if f in parts):
        check(folder / format, f"{cf}/{format}")
    if REEL in parts:
        render_reel(folder / REEL, folder / "reel.mp4", f"{cf}/reel", probe, plan=planned.reel)
    if CAROUSEL in parts:
        slides(folder, planned.carousel, post=post, source=paths.post_folder(cf, content))
    if IMAGE in parts:
        image = renderer.current().snapshot(folder / IMAGE, planned.image)
        shutil.move(image, folder / "image.jpg")
    if CAPTION in parts:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "caption.txt").write_text(post["caption"] + "\n")
    handoff.write(cf, post, content, folder, formats=parts, reel=planned.reel)
    if set(parts) - {CAPTION}:
        checked_after_render(cf, folder)


def checked_after_render(cf: str, folder: Path) -> None:
    """The project's checks after the render (`[checks] after_render`) on the rendered `folder`
    of the post: a failing one stops with its output (the files stay, to look at), one that cannot
    run stops with exit 3."""
    config = project()
    if not config.after_render_checks:
        return
    report = checks.after_render(config.after_render_checks, folder, config.root)
    if report.failures:
        sys.exit(report.failure_message(cf))
    if report.unavailable:
        print(report.unavailable_message(cf), file=sys.stderr)
        sys.exit(checks.UNAVAILABLE)


def check(project: Path, label: str) -> None:
    """The check of the project by the Renderer: it stops on what does not render cleanly."""
    renderer.current().check(project, label)


def render_reel(
    project: Path,
    target: Path,
    label: str,
    probe: MediaProbe | None = None,
    *,
    plan: compose.ReelPlan | None = None,
) -> None:
    """The reel as MP4, made by the Renderer and brought to the social level; stops if it stays
    off level or is slow (reel_checks.py). Whether its audio is checked comes from its Scene Plan
    (its music and Voiceover); a reel made without one, a promotional reel, takes the music and
    Voiceover its Renderer finds in the project. The probe reads the MP4, ffprobe and ffmpeg by
    default."""
    made = renderer.current()
    made.video(project, target)
    audio = reel_checks.facts(plan) if plan else made.audio(project)
    found = reel_checks.problems(target, audio, probe or media_probe.FFMPEG)
    if found:
        sys.exit(f"{label}: " + "\n".join(found))


# The fields of a post that no slide draws: a change in them renders no slide again.
UNDRAWN = ("caption",)
# The lists of slides of a post: each slide goes into its own key, never into the others'.
SLIDE_LISTS = ("slides", "news")


def slide_keys(post: dict, source: Path, plan: compose.CarouselPlan) -> list[str]:
    """The key of each slide of the carousel: the slide in its Scene Plan (its fields, block,
    number of the total, time), the post's other drawn fields (a hook or a name a template may
    show anywhere), the files of the post but copy.json, the brand pack, the engine and the
    Renderer (delivery.slide_fingerprint)."""
    base = delivery.slide_fingerprint(source)
    shared = {k: v for k, v in post.items() if k not in UNDRAWN and k not in SLIDE_LISTS}
    keys = []
    for slide in plan.slides:
        data = {
            "base": base,
            "renderer": type(renderer.current()).__name__,
            "post": shared,
            "slide": slide.slide,
            "block": slide.block,
            "number": slide.number,
            "total": plan.total,
            "start": slide.start,
            "seconds": slide.seconds,
        }
        text = json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)
        keys.append(hashlib.sha256(text.encode()).hexdigest()[:24])
    return keys


def slides(
    folder: Path,
    plan: compose.CarouselPlan,
    *,
    post: dict | None = None,
    source: Path | None = None,
) -> None:
    """The slides of the carousel as JPEG, in place of the previous ones: post-1.jpg, post-2.jpg,
    … in the order of the plan; an animated slide is an MP4 (post-N.mp4) in its place. With the
    `post` and its `source` folder each slide is cached under its key (slide_keys) in
    carousel/.slides/: the Renderer takes only the slides whose key is not there, and the cache
    keeps only the keys of this carousel. Without them every slide is taken."""
    if post is None or source is None:
        images = renderer.current().slides(folder / CAROUSEL, plan)
        clear_slides(folder)
        for number, image in enumerate(images, start=1):
            suffix = ".mp4" if image.suffix.lower() == ".mp4" else ".jpg"
            shutil.move(image, folder / f"post-{number}{suffix}")
        return
    keys = slide_keys(post, source, plan)
    cache = folder / CAROUSEL / delivery.SLIDE_CACHE

    def cached(key: str) -> Path | None:
        return next((path for path in cache.glob(f"{key}.*") if path.is_file()), None)

    pairs = zip(plan.slides, keys, strict=True)
    missing = [(slide, key) for slide, key in pairs if cached(key) is None]
    if missing:
        subset = replace(plan, slides=tuple(slide for slide, _ in missing))
        images = renderer.current().slides(folder / CAROUSEL, subset)
        if len(images) != len(missing):
            # Which slide each image is cannot be known: nothing is cached, and the carousel is
            # taken whole as before the cache, for the checks to name what is missing.
            shutil.rmtree(cache, ignore_errors=True)
            slides(folder, plan)
            return
        cache.mkdir(parents=True, exist_ok=True)
        for (_, key), image in zip(missing, images, strict=True):
            suffix = ".mp4" if image.suffix.lower() == ".mp4" else ".jpg"
            shutil.move(image, cache / f"{key}{suffix}")
    clear_slides(folder)
    for number, key in enumerate(keys, start=1):
        if image := cached(key):
            shutil.copyfile(image, folder / f"post-{number}{image.suffix}")
    for path in cache.glob("*") if cache.is_dir() else ():
        if path.stem not in keys:
            path.unlink()
