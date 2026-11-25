"""From copy.json to the HyperFrames projects in out/<cf>/, one per format (fill), then the reel
as MP4, the slides as JPEG and the caption (render); the preview of the models from their examples
(sync)."""

import json
import math
import re
import shutil
import subprocess
import sys
from collections.abc import Collection
from pathlib import Path

from reelforge.blocks import CATALOG, ILLUSTRATIONS

from . import brand, compose, loudness, motion, paths, voiceover
from .assets import music, sync
from .content import composed
from .models import Model, all_models, model_of
from .paths import FORMATS, PREVIEW
from .presenter import dress, pose

# The two formats of a post, the carousel first and then the reel: one project each.
CAROUSEL, REEL = "carousel", "reel"
# The pieces of a render: the two formats and the caption; `render <cf> <piece>` redoes only one.
# The names of the first release (carosello, didascalia) still work as aliases.
CAPTION = "caption"
PARTS = {
    "reel": REEL,
    "carousel": CAROUSEL,
    "caption": CAPTION,
    "carosello": CAROUSEL,
    "didascalia": CAPTION,
}
# The HyperFrames files of a format, copied into the project; compose writes the page.
PROJECT_FILES = ("hyperframes.json", "meta.json", "package.json")
# Where `reelforge sync` writes the preview of the models, inside the renders folder.
PREVIEW_FOLDER = "preview"
# The HyperFrames version a script of package.json pins: `npx --yes hyperframes@0.8.204 check`.
PINNED = re.compile(r"\bhyperframes@(\d[\w.+-]*)")


def _folders(content: Path | None, out: Path | None) -> tuple[Path, Path]:
    """The chosen content and renders or, without, the project's."""
    return (
        paths.CONTENT if content is None else content,
        paths.OUT if out is None else out,
    )


def prepare(cf: str, content: Path | None = None, out: Path | None = None) -> None:
    """The post of content/<cf>/ in its two formats, in out/<cf>/carousel/ and out/<cf>/reel/:
    the blocks its model picks, with the composed texts; a trial post reads and writes everything
    in examples/<name>/. Without folders, the project's (reelforge.toml)."""
    content, out = _folders(content, out)
    post = composed(cf, content)
    model = model_of(post)
    scenes = model.reel(post)
    # Before anything is written: a voiceover that does not fit the reel stops here.
    spoken = voiceover.found(cf, content, len(scenes))
    # Without a presenter in the brand pack the blocks remove her (presenter.staged).
    presenter = brand.current().presenter
    for format, slides in ((CAROUSEL, model.carousel(post)), (REEL, scenes)):
        project = out / cf / format
        project.mkdir(parents=True, exist_ok=True)
        for name in PROJECT_FILES:
            shutil.copy(FORMATS / format / name, project / name)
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
            if poses:
                dress(project, presenter, post.get("outfit", presenter.base_outfit), poses)
        if "images" in post:
            # The approved illustrations sit next to copy.json (content.composed).
            illustrations = project / ILLUSTRATIONS
            shutil.rmtree(illustrations, ignore_errors=True)
            if post["images"]:
                illustrations.mkdir(parents=True)
            for image in post["images"]:
                shutil.copy(image, illustrations / image.name)
        if format == CAROUSEL:
            compose.carousel(project, post, slides)
        else:
            # The voiceover, if the post has one (voiceover.found): without, not even the copy of
            # a previous fill, which would make the render take the reel as voiced.
            (project / voiceover.ASSET).unlink(missing_ok=True)
            if spoken:
                shutil.copy(spoken.wav, project / voiceover.ASSET)
            seconds = compose.reel(project, post, slides, model, spoken)
            music(project, cf, math.ceil(seconds))
        print(project)


def examples_of(model: Model) -> Path:
    """The folder with the example post of `model`, in <folder>/<model>/: the brand pack's
    (`[models].examples`) if it has one, otherwise the engine's (reelforge/examples/)."""
    folder = brand.current().examples
    if folder and (folder / model.name).is_dir():
        return folder
    return PREVIEW


def preview() -> None:
    """The preview of the models: one example post per model, with all the blocks of the
    catalog, in the two formats in out/preview/<model>/, to open with `npx hyperframes preview`."""
    for model in all_models():
        prepare(model.name, examples_of(model), paths.OUT / PREVIEW_FOLDER)


def hyperframes_command(project: Path, *args: str) -> list[str]:
    """`npx hyperframes` at the version the scripts of the project's package.json pin (copied
    from the format): without it npx would take the latest, whose check may judge differently.
    Stops if the pin is missing or if the scripts pin different versions."""
    package = project / "package.json"
    text = package.read_text() if package.is_file() else ""
    versions = sorted(set(PINNED.findall(text)))
    if len(versions) != 1:
        found = ", ".join(versions) or "none"
        sys.exit(
            f"{package}: the scripts must pin one HyperFrames, as hyperframes@<version>"
            f" (found: {found})"
        )
    return ["npx", "--yes", f"hyperframes@{versions[0]}", *args]


def hyperframes(project: Path, *args: str) -> None:
    subprocess.run(
        hyperframes_command(project, *args), cwd=project, check=True, capture_output=True
    )


def layout_problems(report: dict) -> list[str]:
    """The cut or misplaced texts that the HyperFrames check reports as warnings, not only as
    errors: for example the card of the reel of an explainer that does not fit its band, above
    the presenter. The `info` ones are the animated entrances, which pass."""
    return [
        f"{finding['time']:.1f} s, {finding.get('selector', '')}: {finding['message']}"
        for finding in report.get("layout", {}).get("findings", [])
        if finding["severity"] in ("warning", "error")
    ]


def clear_slides(folder: Path) -> None:
    """Removes the slides of the previous render: if the post has fewer, the extra ones would
    stay, and a tool that loads every post-N.jpg of the folder would pick them up."""
    for slide in folder.glob("post-*.jpg"):
        slide.unlink()


def render(
    cf: str,
    content: Path | None = None,
    out: Path | None = None,
    parts: Collection[str] = (CAROUSEL, REEL, CAPTION),
) -> None:
    """The reel as MP4, the slides as JPEG (the Instagram API wants JPEG) and the caption, or only
    the pieces in `parts`: the other files of the previous render stay."""
    content, out = _folders(content, out)
    folder = out / cf
    post = composed(cf, content)
    for format in (f for f in (CAROUSEL, REEL) if f in parts):
        check(folder / format, f"{cf}/{format}")
    if REEL in parts:
        render_reel(folder / REEL, folder / "reel.mp4", f"{cf}/reel")
    if CAROUSEL in parts:
        slides(folder)
    if CAPTION in parts:
        (folder / "caption.txt").write_text(post["caption"] + "\n")


def check(project: Path, label: str) -> None:
    """The HyperFrames check, and the cut texts it reports only as warnings."""
    done = subprocess.run(
        hyperframes_command(project, "check", "--json"),
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        sys.exit(f"{label}: the HyperFrames check fails (.hyperframes/artifacts/checks/)")
    problems = layout_problems(json.loads(done.stdout))
    if problems:
        sys.exit(f"{label}: something goes out of its box\n" + "\n".join(problems))


def render_reel(project: Path, target: Path, label: str) -> None:
    """The reel as MP4, brought to the social level; stops if it stays off level or is slow. A
    silent reel (no music in the brand pack and no voiceover) keeps the level of its sound effects:
    only its peak is checked."""
    hyperframes(project, "render", "--output", str(target))
    voiced = (project / voiceover.ASSET).is_file()
    if not voiced and loudness.silent(project / "assets/music.mp3"):
        level = loudness.problems(loudness.measure(target), music=False)
    else:
        level = loudness.problems(loudness.normalize(target))
    if level:
        sys.exit(f"{label}: audio off level (reelforge/loudness.py)\n" + "\n".join(level))
    slow = motion.problems(motion.motion(target))
    if slow:
        sys.exit(f"{label}: too slow (reelforge/motion.py)\n" + "\n".join(slow))


def slides(folder: Path) -> None:
    """The slides of the carousel as JPEG, in place of the previous ones."""
    carousel = folder / CAROUSEL
    # One slide per second: each is captured halfway.
    seconds = int(compose.ROOT_DURATION.search((carousel / "index.html").read_text())[2])
    snapshots = carousel / ".hyperframes/slides"
    times = ",".join(f"{n + 0.5}" for n in range(seconds))
    hyperframes(carousel, "snapshot", "--at", times, "--no-end", "--output", str(snapshots))
    clear_slides(folder)
    for number, png in enumerate(sorted(snapshots.glob("frame-*.png")), start=1):
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(png),
                "-q:v",
                "2",
                str(folder / f"post-{number}.jpg"),
            ],
            check=True,
        )
