"""From copy.json to one project per format in out/<cf>/ (fill), then the reel as MP4, the
carousel slides and standalone image as JPEG, and the caption (render). The Engine hands Scene
Plans to the Renderer, which writes the projects, checks them, renders the video and captures
the stills. Level and motion checks on the MP4 stay here. Sync previews the models from examples.
"""

import math
import shutil
import subprocess
import sys
from collections.abc import Collection
from dataclasses import replace
from pathlib import Path

from reelforge.blocks import CATALOG, ILLUSTRATIONS

from . import (
    brand,
    compose,
    config,
    handoff,
    loudness,
    motion,
    paths,
    presenter_track,
    renderer,
    voiceover,
)
from .assets import music, sync
from .content import composed
from .models import Model, all_models, model_of
from .paths import PREVIEW
from .presenter import dress, outfit_of, pose

# The formats of a post, one project each.
CAROUSEL, REEL, IMAGE = "carousel", "reel", "image"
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
) -> None:
    """Prepare the selected formats in out/<cf>/<format>/, defaulting to page.formats.
    A trial post reads and writes everything in examples/<name>/. Without folders, use the
    project's (reelforge.toml). The Renderer writes each project from its Scene Plan, after
    the assets of the post are in it."""
    content, out = _folders(content, out)
    if formats is None:
        formats = config.project().formats
    post = composed(cf, content)
    model = model_of(post)
    scenes = model.reel(post) if REEL in formats else []
    # Before anything is written: a voiceover that does not fit the reel stops here.
    spoken = voiceover.found(cf, content, len(scenes)) if REEL in formats else None
    spoken = presenter_track.attached(cf, content, spoken)
    selected = []
    if CAROUSEL in formats:
        selected.append((CAROUSEL, model.carousel(post)))
    if REEL in formats:
        selected.append((REEL, scenes))
    if IMAGE in formats:
        selected.append((IMAGE, [model.image_slide(post)]))
    # Without a presenter in the brand pack the blocks remove her (presenter.staged).
    presenter = brand.current().presenter
    project_renderer = renderer.current()
    for format, slides in selected:
        project = out / cf / format
        project.mkdir(parents=True, exist_ok=True)
        # The cover: the art of the brand pack, if it has one (assets.sync).
        sync(project, post, cf, content)
        if presenter:
            # The poses of the roles of the blocks and those the slides pick.
            poses = tuple(
                dict.fromkeys(
                    name
                    for slide in slides
                    for name in (
                        *(pose(presenter, role) for role in CATALOG[slide["kind"]].poses),
                        *filter(None, [slide.get("pose")]),
                    )
                )
            )
            if format == REEL:
                poses += switched(presenter, post, spoken)
            if poses:
                dress(project, presenter, outfit_of(post, presenter), poses)
        if "images" in post:
            # The approved illustrations sit next to copy.json (content.composed).
            illustrations = project / ILLUSTRATIONS
            shutil.rmtree(illustrations, ignore_errors=True)
            if post["images"]:
                illustrations.mkdir(parents=True)
            for image in post["images"]:
                shutil.copy(image, illustrations / image.name)
        if format == CAROUSEL:
            project_renderer.carousel(project, post, compose.carousel_plan(slides))
        elif format == IMAGE:
            project_renderer.image(project, post, compose.image_plan(slides[0]))
        else:
            voiceover.place(project, spoken)
            plan = compose.reel_plan(post, slides, spoken)
            source = music(project, cf, math.ceil(plan.seconds))
            if source:
                volume = compose.UNDER_VOICEOVER if spoken else compose.MUSIC.volume
                plan = replace(
                    plan,
                    music=replace(compose.MUSIC, src=source, seconds=plan.seconds, volume=volume),
                )
            project_renderer.reel(project, post, plan)
        print(project)


def switched(presenter: brand.Presenter, post: dict, spoken: voiceover.Voiceover | None) -> tuple:
    """The talking poses of the post's outfit the pose track of the Voiceover switches to, which
    the reel must dress too (pose_track.py)."""
    if spoken is None or spoken.track is None:
        return ()
    talking = presenter.talking.get(outfit_of(post, presenter), ())
    return tuple(dict.fromkeys(pose for _, pose in spoken.track.poses if pose in talking))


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
    stay, and a tool that loads every post-N.jpg of the folder would pick them up."""
    for slide in folder.glob("post-*.jpg"):
        slide.unlink()


def render(
    cf: str,
    content: Path | None = None,
    out: Path | None = None,
    parts: Collection[str] | None = None,
) -> None:
    """Render the requested pieces, defaulting to page.formats plus the caption, and refresh
    Handoff. Files from other pieces of the previous render stay."""
    content, out = _folders(content, out)
    if parts is None:
        parts = (*config.project().formats, CAPTION)
    folder = out / cf
    post = composed(cf, content)
    for format in (f for f in (CAROUSEL, REEL, IMAGE) if f in parts):
        check(folder / format, f"{cf}/{format}")
    if REEL in parts:
        render_reel(folder / REEL, folder / "reel.mp4", f"{cf}/reel")
    if CAROUSEL in parts:
        slides(folder, compose.carousel_plan(model_of(post).carousel(post)))
    if IMAGE in parts:
        plan = compose.image_plan(model_of(post).image_slide(post))
        image = renderer.current().snapshot(folder / IMAGE, plan)
        shutil.move(image, folder / "image.jpg")
    if CAPTION in parts:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "caption.txt").write_text(post["caption"] + "\n")
    handoff.write(cf, post, folder, formats=parts)


def check(project: Path, label: str) -> None:
    """The check of the project by the Renderer: it stops on what does not render cleanly."""
    renderer.current().check(project, label)


def render_reel(project: Path, target: Path, label: str) -> None:
    """The reel as MP4, made by the Renderer and brought to the social level; stops if it stays
    off level or is slow. A silent reel (no music in the brand pack and no voiceover) keeps the
    level of its project effects: only its peak is checked. Without an audio stream only the
    motion check applies."""
    renderer.current().video(project, target)
    if not has_audio(target):
        level = []
    elif not voiceover.voiced(project) and loudness.silent(project / "assets/music.mp3"):
        level = loudness.problems(loudness.measure(target), music=False)
    else:
        level = loudness.problems(loudness.normalize(target))
    if level:
        sys.exit(f"{label}: audio off level (reelforge/loudness.py)\n" + "\n".join(level))
    slow = motion.problems(motion.motion(target))
    if slow:
        sys.exit(f"{label}: too slow (reelforge/motion.py)\n" + "\n".join(slow))


def has_audio(target: Path) -> bool:
    """A video without an audio stream needs no audio-level check; motion still applies."""
    done = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            target,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return bool(done.stdout.strip())


def slides(folder: Path, plan: compose.CarouselPlan) -> None:
    """The slides of the carousel as JPEG, taken by the Renderer from its Scene Plan, in place of
    the previous ones: post-1.jpg, post-2.jpg, … in the order of the plan."""
    images = renderer.current().slides(folder / CAROUSEL, plan)
    clear_slides(folder)
    for number, image in enumerate(images, start=1):
        shutil.move(image, folder / f"post-{number}.jpg")
