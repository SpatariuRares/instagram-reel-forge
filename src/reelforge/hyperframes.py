"""HyperFrames, the Renderer of `providers.renderer = "hyperframes"` (renderer.py): from the Scene
Plans of a post to the HyperFrames projects of its formats, each in the page of its format
(reelforge/formats/<format>/hyperframes/) with the fragments of its blocks (the templates in
reelforge/blocks/<block>/hyperframes/ and in the brand pack's), the theme and the composition
variables; then the HyperFrames check, the reel as MP4 and stills as JPEG. It stages what the
Scene Plans point to in the project's assets/ (the sounds, the presenter poses, the
illustrations, the cover art) with the tokens, fonts and effects of the brand pack. The only
module that writes HyperFrames pages, knows their assets/ layout or runs `npx hyperframes`."""

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from pathlib import Path

from reelforge.blocks import (
    CATALOG,
    ILLUSTRATIONS,
    LOOP,
    POSTER,
    PRESENTER_IMAGE,
    Block,
    Fill,
    Sound,
    is_animated,
)
from reelforge.blocks.scene3d import scene_data

from . import brand, media_probe, three
from .brand import Presenter
from .compose import (
    CarouselPlan,
    CarouselSlide,
    FootageTrack,
    ImagePlan,
    Overlay,
    ReelPlan,
    Sources,
    TalkingScene,
)
from .language import localized
from .paths import ASSETS, FORMATS
from .presenter import SHEETS, Patch, Talking, pose
from .reel_checks import ReelFacts

# The HyperFrames files of a format, copied into the project; the writer makes the page.
PROJECT_FILES = ("hyperframes.json", "meta.json", "package.json")
# The HyperFrames version a script of package.json pins: `npx --yes hyperframes@0.8.204 check`.
PINNED = re.compile(r"\bhyperframes@(\d[\w.+-]*)")
GSAP_URL = "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"
# Between apostrophes in hand-written pages, between quotes when the HyperFrames app saves them.
VARIABLES = re.compile(r"""data-composition-variables=(?:'([^']*)'|"([^"]*)")""")
SECTION_START = re.compile(r'(<section\b[^>]*?data-start=")\d+(")')
COUNT = re.compile(r'(class="count">)[^<]*(<)')
ROOT_DURATION = re.compile(r'(id="root"[^>]*?data-duration=")([\d.]+)"')
# The start and the duration of the scene, on the root element of the fragment.
TIMES = re.compile(r'data-start="[\d.]+" data-duration="[\d.]+"')
TRACK = re.compile(r'data-track-index="(\d+)"')
# Match attributes within a parsed start tag, keeping the original spelling and spacing.
FRAME_ATTRIBUTES = re.compile(r"""\s+([^\s=/><"']+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>]+))?""")
# A sound written in a template, the layout before the sounds were data of BLOCK.
AUDIO = re.compile(r"<audio\b", re.IGNORECASE)
# The tracks of the sounds of the reel format: HyperFrames mixes the sounds in page order, which
# the writer sets by track, and another order changes the audio. The whooshes of the cuts on one
# track, the music on theirs before them or on the next one after them, as the Scene Plan says;
# the sounds of a block have their tracks in its reel.json (mixing), the Voiceover one above all
# the others.
CUT_TRACK = 3
# The ids the HyperFrames app gave the music and the whoosh, kept so the projects do not change.
MUSIC_ID, WHOOSH_ID = "hf-o2hm", "hf-9x5y"
# Where the reel project keeps the sounds of its Scene Plan (staged_sounds).
MUSIC_ASSET, VOICE_ASSET, EFFECTS = "assets/music.mp3", "assets/voice.wav", "assets/sfx"
# Where a project keeps the presenter poses of its Scene Plan (staged_sources); the blocks name
# them there (blocks.PRESENTER_IMAGE).
PRESENTER = "assets/presenter"
# Where a post with a 3D scene finds the Three.js models of the brand pack (staged_three).
THREE_ASSETS = "assets/three"
# The elements of a fragment that show the presenter: a <div> with only the <img> inside, or the
# <img> alone.
SHOWN = (
    re.compile(r'\n?[ \t]*<div [^>]*><img [^>]*src="assets/presenter/[^"]*"[^>]*></div>'),
    re.compile(r'\n?[ \t]*<img [^>]*src="assets/presenter/[^"]*"[^>]*>'),
)
FONT_STACK = re.compile(r"\s*--font-(display|body):")
# Fonts, reset and brand, the same in all the formats; the font stacks come from the brand pack.
BASE_CSS = ASSETS / "base.css"
FONT_STACKS = "/* font stacks */\n"
# The art of a brand pack without `cover.art`: the formats mask the cover with assets/art.svg,
# and a missing file is an error of the HyperFrames check.
NO_ART = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"></svg>\n'
# Where the blocks go in the page: their CSS, the slides or the scenes, their scripts.
STYLES, PARTS, SCRIPTS = "      /* blocks */\n", "      <!-- blocks -->\n", "      // blocks\n"
# The presenter of a scene with a presenter track: her element with the pose image alone in it.
TALKING = re.compile(r'(<div [^>]*class="presenter[^"]*"[^>]*)>(<img [^>]*>)</div>')
# In a reel with a presenter track, the hop of the page skips a talking presenter: the talking
# bob moves her (talk.js).
HOP = "const hop = (target, at) =>"
TALKING_HOP = "const hop = (target, at) => 'talking' in target.dataset ? tl :"
# The bobbing wrapper of a talking presenter, where her poses go when she switches them.
TALK = '<div class="talk">'
# Where the @font-face rules and the logo of the brand pack go in the page.
FONTS, SYMBOL = "      /* fonts */\n", "      <!-- brand symbol -->\n"
# The brand slot of the blocks; brand pack blocks written before the English engine use the
# second spelling, which still works.
HEADERS = ("<!-- brand -->", "<!-- marchio -->")
# A montage: where the project keeps its footage, the blocks of its parts (engine templates
# outside the catalog: no copy.json picks them) and the HTML slots they fill.
FOOTAGE_ASSET = "assets/footage.mp4"
MONTAGE_FOOTAGE, MONTAGE_CAPTIONS = "montage-footage", "montage-captions"
MONTAGE_OVERLAYS = {"opener": "montage-opener", "panel": "montage-panel", "card": "montage-card"}
SAMPLE_IMAGE = f"{ILLUSTRATIONS}/sample.png"
# The animated slides of the carousel, one HyperFrames project each (animated/<n>/), rendered as
# their own video beside the stills of index.html: HyperFrames wants one root page per project.
ANIMATED = "animated"


@dataclass(frozen=True)
class HyperFrames:
    """The HyperFrames Renderer: a project per format, at the HyperFrames version the format
    pins. Without settings, every instance is the same Renderer."""

    name = "hyperframes"
    schema = None

    def carousel(self, project: Path, post: dict, plan: CarouselPlan) -> None:
        staged_sources(project, post, plan.sources)
        copy_project_files(project, "carousel")
        write_carousel(project, post, plan)

    def image(self, project: Path, post: dict, plan: ImagePlan) -> None:
        staged_sources(project, post, plan.sources)
        copy_project_files(project, "image")
        write_image(project, post, plan)

    def reel(self, project: Path, post: dict, plan: ReelPlan) -> None:
        staged_sources(project, post, plan.sources)
        copy_project_files(project, "reel")
        staged_footage(project, plan.footage)
        if plan.footage is not None:
            write_montage(project, post, staged_sounds(project, plan))
            return
        write_reel(project, post, staged_patches(project, staged_sounds(project, plan)))

    def check(self, project: Path, label: str) -> None:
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

    def video(self, project: Path, target: Path) -> None:
        hyperframes(project, "render", "--output", str(target))

    def slides(self, project: Path, plan: CarouselPlan) -> list[Path]:
        """The slides of the carousel as JPEG, in their order: each is captured halfway through
        its seconds in the Scene Plan, then turned into a JPEG next to its capture. A slide with
        its own project (an animated image, animated/<n>/) is rendered from it as an MP4
        instead."""
        times = ",".join(f"{slide.start + slide.seconds / 2:g}" for slide in plan.slides)
        output = project / ".hyperframes/slides"
        # A render of a few slides (the others cached) must not pick up an earlier capture.
        for previous in output.glob("frame-*"):
            previous.unlink()
        images = capture_stills(project, output, times)
        for index, planned in enumerate(plan.slides):
            animated = project / ANIMATED / str(planned.number)
            if index < len(images) and (animated / "index.html").is_file():
                video = (output / f"slide-{planned.number}.mp4").resolve()
                hyperframes(animated, "render", "--output", str(video))
                images[index] = video
        return images

    def snapshot(self, project: Path, plan: ImagePlan) -> Path:
        """Capture halfway through the standalone frame and convert it to one JPEG."""
        screenshots = project.resolve() / ".hyperframes/image"
        for previous in screenshots.glob("frame-*.png"):
            previous.unlink()
        images = capture_stills(project, screenshots, f"{plan.seconds / 2:g}")
        if len(images) != 1:
            sys.exit(f"{project}: expected one image snapshot, found {len(images)}")
        return images[0]

    def audio(self, project: Path) -> ReelFacts:
        music = project / MUSIC_ASSET
        return ReelFacts(music if music.is_file() else None, (project / VOICE_ASSET).is_file())

    def block_problem(self, block: Block) -> str | None:
        """An <audio> in a template of the block, the layout before the sounds were data of
        BLOCK; or a sound of the block without its track in reel.json (mixing)."""
        name, folder = block.folder.name, block.templates(self.name)
        for format in (*block.formats(self.name), "image"):
            path = folder / f"{format}.html"
            if path.is_file() and AUDIO.search(path.read_text()):
                return (
                    f"{path}: the block «{name}» has an <audio> in its template, the old style:"
                    f" declare the sound in BLOCK.sounds as Sound(...) and its track in"
                    f" {self.name}/reel.json"
                )
        if block.sounds and not (folder / "reel.json").is_file():
            ids = ", ".join(sound.id for sound in block.sounds)
            return (
                f"{folder / 'reel.json'}: missing, and the block «{name}» has sounds ({ids}):"
                ' give each its HyperFrames track there, as {"sounds": {"<id>": {"track": <n>}}}'
            )
        for sound in block.sounds:
            if track_of(block, sound) is None:
                return untracked(block, sound)
        return None


def capture_stills(project: Path, output: Path, times: str) -> list[Path]:
    """Capture the requested times and convert the resulting PNGs in frame order."""
    hyperframes(project, "snapshot", "--at", times, "--no-end", "--output", str(output))
    images = []
    for png in sorted(output.glob("frame-*.png")):
        image = png.with_suffix(".jpg")
        media_probe.jpeg(png, image)
        images.append(image)
    return images


def staged_sources(project: Path, post: dict, sources: Sources | None) -> None:
    """The sources of a Scene Plan in the project's assets/: the tokens, fonts and effects of the
    brand pack (base) with the cover art, the presenter poses in PRESENTER and the illustrations
    in ILLUSTRATIONS. Without sources (a plan made by hand) nothing is staged; without poses the
    presenter of a previous fill stays, and a post without illustrations to give leaves theirs."""
    if sources is None:
        return
    cover = sources.cover
    if cover is not None:
        base(project)
        if cover.art:
            cover.art(project, post, cover.cf, cover.content)
        else:
            (project / "assets/art.svg").write_text(NO_ART)
            (project / "assets/cover.css").write_text(
                f":root {{\n  --hook-size: {cover.hook_size}px;\n}}\n"
            )
    staged_three(project, post)
    if sources.presenter is not None:
        target = project / PRESENTER
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(sources.presenter.folder, target, ignore=shutil.ignore_patterns(*SHEETS))
    if sources.illustrations is not None:
        illustrations = project / ILLUSTRATIONS
        shutil.rmtree(illustrations, ignore_errors=True)
        if sources.illustrations:
            illustrations.mkdir(parents=True)
        for image in sources.illustrations:
            shutil.copy(image, illustrations / image.name)
            if is_animated(image.name):
                staged = illustrations / image.name
                loop, poster = (staged.with_name(staged.name + end) for end in (LOOP, POSTER))
                media_probe.animation(staged, loop, poster)


def base(project: Path) -> None:
    """What every project copies, of a post or promotional: tokens and fonts of the brand pack,
    reset and brand, the sounds."""
    pack = brand.current()
    fonts = project / "assets/fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    # The font stacks of the tokens may have system fallbacks (Arial Narrow) the renderer does not
    # have: base.css has its own, with only the loaded files.
    tokens = [line for line in pack.tokens.read_text().splitlines() if not FONT_STACK.match(line)]
    (project / "assets/tokens.css").write_text("\n".join(tokens) + "\n")
    (project / "assets/base.css").write_text(
        BASE_CSS.read_text().replace(FONT_STACKS, pack.font_stacks, 1)
    )
    for font in pack.fonts:
        shutil.copy(font.file, fonts / font.file.name)
    _effects(project, pack.sfx)


def _effects(project: Path, source: Path | None) -> None:
    """Retire only unchanged Engine copies; project clips and replacements are not ours."""
    effects = project / EFFECTS
    manifest = project / "assets/.reelforge-sfx.json"
    if any(path.is_symlink() for path in (effects.parent, effects, manifest)):
        raise brand.BrandError(f"{effects}: effect staging paths must not be symlinks")

    def safe(name: str) -> Path | None:
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            return None
        target = effects / path
        if any((effects / part).is_symlink() for part in (path, *path.parents)):
            return None
        return target

    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    owned = json.loads(manifest.read_text()) if manifest.exists() else {}
    for name, fingerprint in owned.items():
        target = safe(name)
        if (
            fingerprint is not None
            and target
            and target.is_file()
            and digest(target) == fingerprint
        ):
            target.unlink()
    owned_dirs = (name for name, fingerprint in owned.items() if fingerprint is None)
    for name in sorted(owned_dirs, key=lambda name: len(Path(name).parts), reverse=True):
        target = safe(name)
        if target and target.is_dir() and not any(target.iterdir()):
            target.rmdir()
    staged: dict[str, str | None] = {}
    for original in sorted(source.rglob("*")) if source else ():
        name = original.relative_to(source).as_posix()
        target = safe(name)
        if original.is_file() and target and not target.exists():
            effects.mkdir(exist_ok=True)
            for parent in reversed(Path(name).parents[:-1]):
                directory = effects / parent
                if not directory.exists():
                    directory.mkdir()
                    # A null fingerprint records a directory created by staging.
                    staged[parent.as_posix()] = None
            shutil.copy(original, target)
            staged[name] = digest(target)
    if staged:
        manifest.write_text(json.dumps(staged) + "\n")
    else:
        manifest.unlink(missing_ok=True)
    # rmdir never removes project clips, symlinks or nonempty directories.
    if effects.is_dir() and not any(effects.iterdir()):
        effects.rmdir()


def staged(source: str, presenter: Presenter | None) -> str:
    """The fragment of a block with the poses in place of the roles; without a presenter, without
    the elements that show her."""
    if presenter is None:
        for shown in SHOWN:
            source = shown.sub("", source)
        return source
    return PRESENTER_IMAGE.sub(lambda m: f"{PRESENTER}/{pose(presenter, m[1])}.png", source)


def font_faces(pack: brand.Brand) -> str:
    """The @font-face rules of the brand pack's fonts, in the <style> of a page: hyperframes
    render embeds only the fonts declared there. A range of weights is a variable font."""
    rules = []
    for font in pack.fonts:
        lines = [f"font-family: '{font.family}';", f"font-weight: {font.weight};"]
        if font.stretch:
            lines.append(f"font-stretch: {font.stretch};")
        kind = "woff2-variations" if " " in font.weight.strip() else "woff2"
        lines.append(f"src: url('assets/fonts/{font.file.name}') format('{kind}');")
        rules.append("@font-face {\n" + textwrap.indent("\n".join(lines), "  ") + "\n}\n")
    return "".join(rules)


def copy_project_files(project: Path, format: str) -> None:
    for name in PROJECT_FILES:
        shutil.copy(pages(format) / name, project / name)


def pages(format: str) -> Path:
    """The folder of the HyperFrames page of a format and of its project files, named after the
    Renderer like the templates of the blocks."""
    return FORMATS / format / HyperFrames.name


def _write_page(project: Path, source: str) -> None:
    """Keep the default CDN, or stage the operator's offline animation asset with the page."""
    if (local := os.environ.get("REELFORGE_GSAP_PATH")) and GSAP_URL in source:
        asset = Path("assets/gsap.min.js")
        target = project / asset
        try:
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(local, target)
        except OSError as error:
            sys.exit(f"REELFORGE_GSAP_PATH: cannot stage GSAP: {error}")
        source = source.replace(GSAP_URL, asset.as_posix(), 1)
    (project / "index.html").write_text(source)


def template(block: Block, format: str, suffix: str) -> str:
    """A HyperFrames template of a block in a format (html, css, js or json); empty if none."""
    if format == "image" and suffix in ("html", "css"):
        if not (block.templates(HyperFrames.name) / f"image.{suffix}").is_file():
            format = "carousel"
    return block.part(HyperFrames.name, format, suffix)


def write_carousel(project: Path, post: dict, plan: CarouselPlan) -> None:
    """The slides of the carousel from its Scene Plan: each in its order, at its second, with its
    number «n/N»; then the duration of the carousel."""
    slides = [planned.slide for planned in plan.slides]
    used = blocks_of(slides)
    fill = Fill("carousel", project, post)
    parts = [
        numbered(
            CATALOG[planned.block].written(part(planned.slide, "carousel"), planned.slide, fill),
            planned,
            plan.total,
        )
        for planned in plan.slides
    ]
    source = with_variables(assemble("carousel", used, parts), used, post)
    source = ROOT_DURATION.sub(lambda m: f'{m[1]}{plan.seconds:g}"', source, count=1)
    _write_page(project, source)
    shutil.rmtree(project / ANIMATED, ignore_errors=True)
    for planned, filled in zip(plan.slides, parts, strict=True):
        image = str(planned.slide.get("image", ""))
        # Any block that shows the first frame of an animated image (the engine «image» or a
        # brand block built on it, under any name) gets its animated slide.
        shown = f"{ILLUSTRATIONS}/{html.escape(image)}{POSTER}"
        if is_animated(image) and shown in filled:
            write_animated(project, post, planned, filled, image)


def write_animated(
    project: Path, post: dict, planned: CarouselSlide, filled: str, image: str
) -> None:
    """The project of an animated slide (animated/<n>/, with the files and the assets of the
    carousel): the slide as the carousel shows it, alone, with its image as a looping video in
    place of the first frame, for as long as the loop."""
    loop = project / ILLUSTRATIONS / (image + LOOP)
    seconds = media_probe.duration(loop) if loop.is_file() else media_probe.LOOP_MIN
    shown = re.escape(f"{ILLUSTRATIONS}/{html.escape(image)}{POSTER}")
    poster = re.compile(rf'<img\b([^>]*?)\ssrc="{shown}"([^>]*?)\s*/?>')
    video = (
        rf'<video\1 id="animated-image" src="{ILLUSTRATIONS}/{html.escape(image)}{LOOP}"'
        rf' muted playsinline data-start="0" data-duration="{seconds:g}"\2></video>'
    )
    frame, found = poster.subn(lambda m: m.expand(video).replace(' alt=""', ""), filled, count=1)
    if not found:
        sys.exit(f"{project}: slide {planned.number} has no place for the animated {image}")
    block = CATALOG[planned.block]
    frame = _time_frame(frame, planned.block, seconds)
    source = with_variables(assemble("carousel", [block], [frame]), [block], post)
    source = ROOT_DURATION.sub(lambda m: f'{m[1]}{seconds:g}"', source, count=1)
    target = project / ANIMATED / str(planned.number)
    target.mkdir(parents=True)
    for name in PROJECT_FILES:
        shutil.copy(project / name, target / name)
    shutil.copytree(project / "assets", target / "assets")
    _write_page(target, source)


class _FrameRoot(HTMLParser):
    """Locate the block root without reserializing the rest of the HTML fragment."""

    def __init__(self, block: str) -> None:
        super().__init__(convert_charrefs=False)
        self.block = block
        self.match: tuple[int, int, str] | None = None
        self.legacy_root: tuple[int, int, str] | None = None
        self.seen_element = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.match is None and ("data-block", self.block) in attrs:
            self.match = (*self.getpos(), self.get_starttag_text())
        # Only the first element can be a legacy root; never retime a descendant as fallback.
        if not self.seen_element and tag == "section":
            names = {name for name, _ in attrs}
            if "data-block" not in names and {"data-start", "data-duration"} <= names:
                self.legacy_root = (*self.getpos(), self.get_starttag_text())
        self.seen_element = True


def _time_frame(source: str, block: str, seconds: int) -> str:
    root = _FrameRoot(block)
    root.feed(source)
    match = root.match or root.legacy_root
    if match is None:
        return source
    line, column, tag = match
    offset = sum(len(prefix) + 1 for prefix in source.split("\n", line)[: line - 1]) + column
    timing = {"data-start": 0, "data-duration": seconds}

    def set_timing(attr: re.Match[str]) -> str:
        name, value = attr.groups()
        if name.lower() not in timing or value is None:
            return attr[0]
        quote = value[0] if value.startswith(('"', "'")) else ""
        return f"{attr[0][: -len(value)]}{quote}{timing[name.lower()]:g}{quote}"

    return source[:offset] + FRAME_ATTRIBUTES.sub(set_timing, tag) + source[offset + len(tag) :]


def write_image(project: Path, post: dict, plan: ImagePlan) -> None:
    """Reuse the carousel's 4:5 shell, with one static frame and no navigation chrome."""
    block = CATALOG[plan.block]
    # Existing brand-pack fills expect a carousel or reel context. Use the still-slide variant.
    fill = Fill("carousel", project, post)
    slide = plan.slide
    frame = block.written(part(slide, "image"), slide, fill)
    frame = _time_frame(frame, plan.block, plan.seconds)
    page = (pages("carousel") / "index.html").read_text()
    styles = textwrap.indent((pages("image") / "image.css").read_text(), "      ")
    page = page.replace("    </style>", f"{styles}    </style>", 1)
    source = with_variables(assemble("image", [block], [frame], page), [block], post)
    source = ROOT_DURATION.sub(lambda m: f'{m[1]}{plan.seconds:g}"', source, count=1)
    _write_page(project, source)


def staged_sounds(project: Path, plan: ReelPlan) -> ReelPlan:
    """The reel Scene Plan with its sounds in the project's assets/: the music in MUSIC_ASSET and
    the Voiceover in VOICE_ASSET, copied from their sources, and without them not even the copy of a
    previous fill, which would make the render take the reel as scored or voiced; the effects in
    EFFECTS, where base copied the brand pack's effects folder. A relative source, the
    literal `src` of a block, is already a path in the project and stays as it is."""
    scenes = tuple(
        replace(scene, sounds=tuple(_effect(project, sound) for sound in scene.sounds))
        for scene in plan.scenes
    )
    cuts = tuple(
        replace(cut, whoosh=_effect(project, cut.whoosh) if cut.whoosh else None)
        for cut in plan.cuts
    )
    music = _copied(project, plan.music, MUSIC_ASSET)
    voiceover = _copied(project, plan.voiceover, VOICE_ASSET)
    return replace(plan, scenes=scenes, cuts=cuts, music=music, voiceover=voiceover)


def staged_patches(project: Path, plan: ReelPlan) -> ReelPlan:
    """The reel Scene Plan with the mouth and eyelid patches of its talking presenter in PRESENTER
    of the project, each at its path inside the outfit folder staged_sources copied there; a
    source elsewhere is copied there by its name. Their sources become paths inside PRESENTER,
    where the page finds them."""
    wardrobe = plan.sources.presenter if plan.sources else None
    folder = wardrobe.folder.absolute() if wardrobe else None

    def staged(patch: Patch) -> Patch:
        source = Path(patch.src)
        if not source.is_absolute():
            return patch
        if folder is not None and source.is_relative_to(folder):
            return replace(patch, src=source.relative_to(folder).as_posix())
        target = project / PRESENTER / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, target)
        return replace(patch, src=source.name)

    def mouths(pose: Talking) -> Talking:
        return replace(pose, mouths=tuple((viseme, staged(p)) for viseme, p in pose.mouths))

    def presenter(scene: TalkingScene | None) -> TalkingScene | None:
        if scene is None:
            return None
        blink = scene.blink and replace(
            scene.blink, eyelids=tuple((name, staged(p)) for name, p in scene.blink.eyelids)
        )
        poses = tuple((at, mouths(pose)) for at, pose in scene.poses)
        return replace(scene, pose=mouths(scene.pose), poses=poses, blink=blink)

    scenes = tuple(replace(scene, presenter=presenter(scene.presenter)) for scene in plan.scenes)
    return replace(plan, scenes=scenes)


def _copied(project: Path, sound: Sound | None, asset: str) -> Sound | None:
    """`sound` with its source copied to `asset` in the project; without it, no copy there."""
    target = project / asset
    if sound is None:
        target.unlink(missing_ok=True)
        return None
    if not Path(sound.src).is_absolute():
        return sound
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(sound.src, target)
    return replace(sound, src=asset)


def _effect(project: Path, sound: Sound) -> Sound:
    """An effect in EFFECTS of the project, at its path inside the brand pack's effects folder,
    which base already copied; a source elsewhere is copied by its name if missing."""
    source = Path(sound.src)
    if not source.is_absolute():
        return sound
    folder = brand.current().sfx
    inside = folder is not None and source.is_relative_to(folder.absolute())
    name = source.relative_to(folder.absolute()).as_posix() if inside else source.name
    target = project / EFFECTS / name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, target)
    return replace(sound, src=f"{EFFECTS}/{name}")


def write_reel(project: Path, post: dict, plan: ReelPlan) -> None:
    """The HyperFrames composition of a Scene Plan of the reel: each scene in the fragment of its
    block at the start and for the length of the plan, and the wipe of each cut; then every sound
    of the plan as a clip, at the end in the order of their tracks (HyperFrames mixes them in page
    order), the Voiceover on a track above all the others; then the duration."""
    slides = [scene.slide for scene in plan.scenes]
    used = blocks_of(slides)
    fill = Fill("reel", project, post)
    page = (pages("reel") / "index.html").read_text()
    parts = []
    for scene in plan.scenes:
        source = CATALOG[scene.block].written(part(scene.slide, "reel"), scene.slide, fill)
        times = f'data-start="{scene.start:g}" data-duration="{scene.seconds:g}"'
        if scene.presenter:
            source = talking(source, scene.presenter)
        if scene.presenter and scene.presenter.poses:
            source = posed(source, scene.presenter)
        if scene.presenter and scene.presenter.blink:
            source = blinking(source, scene.presenter)
        parts.append(TIMES.sub(times, source, count=1))
    for cut in plan.cuts:
        parts.append(
            (pages("reel") / "cut.html")
            .read_text()
            .replace('data-start="0"', f'data-start="{cut.start:g}"')
            .replace("--color-action", f"--color-{cut.colour}")
        )
    music_track = CUT_TRACK + 1 if plan.music_after_cuts else CUT_TRACK
    music = Clip(plan.music, music_track, MUSIC_ID) if plan.music else None
    clips = [
        *([music] if music else []),
        *(
            Clip(sound, *mixing(CATALOG[scene.block], sound))
            for scene in plan.scenes
            for sound in scene.sounds
        ),
        *(Clip(cut.whoosh, CUT_TRACK, WHOOSH_ID) for cut in plan.cuts if cut.whoosh),
    ]
    if plan.voiceover:
        tracks = [
            *(int(n) for n in TRACK.findall("".join([page, *parts]))),
            *(c.track for c in clips),
        ]
        clips.append(Clip(plan.voiceover, 1 + max(tracks)))
    clips.sort(key=lambda c: c.track)
    # The talking presenter (talk), her pose changes (poses) and her blinks (blink); the hop of
    # the page skips her, the talking bob moves her.
    if any(scene.presenter for scene in plan.scenes):
        page = with_assets(page, "talk").replace(HOP, TALKING_HOP, 1)
    if any(scene.presenter and scene.presenter.poses for scene in plan.scenes):
        page = with_assets(page, "poses")
    if any(scene.presenter and scene.presenter.blink for scene in plan.scenes):
        page = with_assets(page, "blink")
    # The music keeps the indentation it had in the page, so the projects do not change.
    audio = [("      " if c is music else "") + clip(c) for c in clips]
    source = assemble("reel", used, parts + audio, page)
    source = ROOT_DURATION.sub(
        lambda m: f'{m[1]}{plan.seconds:g}"', with_variables(source, used, post)
    )
    _write_page(project, source)


def staged_footage(project: Path, footage: FootageTrack | None) -> None:
    """The footage of a montage in FOOTAGE_ASSET of the project, linked when it can be (the same
    disk: it is large) or copied; without one, not even the copy of a previous fill."""
    target = project / FOOTAGE_ASSET
    target.unlink(missing_ok=True)
    if footage is None:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(footage.src, target)
    except OSError:
        shutil.copyfile(footage.src, target)


def write_montage(project: Path, post: dict, plan: ReelPlan) -> None:
    """The HyperFrames composition of a montage: the footage as one <video> from 0 to its end
    (muted when the reel has its Voiceover, the cleaned voice of the same cuts), the overlays in
    the fragments of their blocks at their times, a caption per group with its words, then the
    Voiceover as a clip on a track above all the others and the duration."""
    page = (pages("reel") / "index.html").read_text()
    footage = plan.footage
    video = _montage_part(MONTAGE_FOOTAGE, 0, footage.seconds)
    sound = ' data-has-audio="true"' if footage.audio else " muted"
    parts = [video.replace(" playsinline", f" playsinline{sound}", 1)]
    for overlay in plan.overlays:
        parts.append(overlaid(overlay))
    for group in plan.captions:
        spoken = "".join(
            f'<span class="caption-word" data-at="{word.start:g}" data-on="0">'
            f"{html.escape(word.text, quote=False)}</span>"
            for word in group.words
        )
        source = _montage_part(MONTAGE_CAPTIONS, group.start, round(group.end - group.start, 2))
        parts.append(source.replace("<!-- words -->", spoken, 1))
    used = [
        Block(name)
        for name in dict.fromkeys(
            [
                MONTAGE_FOOTAGE,
                *(MONTAGE_OVERLAYS[o.kind] for o in plan.overlays),
                *([MONTAGE_CAPTIONS] if plan.captions else []),
            ]
        )
    ]
    audio = []
    if plan.voiceover:
        tracks = [int(n) for n in TRACK.findall("".join([page, *parts]))]
        audio.append(clip(Clip(plan.voiceover, 1 + max(tracks))))
    source = assemble("reel", used, parts + audio, page)
    source = ROOT_DURATION.sub(
        lambda m: f'{m[1]}{plan.seconds:g}"', with_variables(source, used, post)
    )
    _write_page(project, source)


def _montage_part(name: str, start: float, seconds: float) -> str:
    """The fragment of a montage block at `start` for `seconds`."""
    source = template(Block(name), "reel", "html")
    return TIMES.sub(f'data-start="{start:g}" data-duration="{seconds:g}"', source, count=1)


def overlaid(overlay: Overlay) -> str:
    """The fragment of an overlay of a montage: the opener with the bars of its voice message,
    an insert with its image, its zoom and the site of its source."""
    name = MONTAGE_OVERLAYS[overlay.kind]
    source = _montage_part(name, overlay.start, overlay.seconds)
    fields = overlay.fields
    if overlay.kind == "opener":
        bars = "".join(
            f'<span class="bar" style="height: {round(level * 100)}%"></span>'
            for level in fields.get("levels", ())
        )
        elapsed = f"0:{min(59, round(overlay.seconds)):02d}"
        return source.replace("<!-- bars -->", bars, 1).replace("<!-- elapsed -->", elapsed, 1)
    image = f"{ILLUSTRATIONS}/{html.escape(fields['image'])}"
    source = source.replace(SAMPLE_IMAGE, image, 1)
    site = fields.get("site")
    tagged = f'<span class="tag">{html.escape(site, quote=False)}</span>' if site else ""
    source = source.replace("<!-- site -->", tagged, 1)
    if zoom := fields.get("zoom"):
        data = (
            f' data-zoom="{zoom["scale"]:g}" data-zoom-x="{zoom["x"]:g}"'
            f' data-zoom-y="{zoom["y"]:g}"'
        )
        source = source.replace(f'data-block="{name}"', f'data-block="{name}"{data}', 1)
    return source


def talking(source: str, scene: TalkingScene) -> str:
    """The presenter of the fragment of a talking scene: the pose in a wrapper that bobs (`talk`)
    with the mouth patches over it; the visemes and the bob of the scene in her data, for
    talk.js."""
    mouths = mouth_patches(scene.pose)
    visemes = html.escape(json.dumps(scene.visemes, separators=(",", ":")))
    bob = html.escape(json.dumps(scene.bob, separators=(",", ":")))
    data = (
        f' data-talking data-frame="{scene.bob_frame:g}" data-visemes="{visemes}" data-bob="{bob}"'
    )
    return TALKING.sub(
        lambda m: (
            f'{m[1]}{data}><div class="talk">{m[2]}<div class="mouths">{mouths}</div></div></div>'
        ),
        source,
        count=1,
    )


def posed(source: str, scene: TalkingScene) -> str:
    """The talking presenter of a scene with pose changes: inside her bobbing wrapper, the pose
    she starts in and each pose she switches to, each with its own mouth patches, in a wrapper
    that pops when she switches (`pop`); the changes in her data, for poses.js."""
    talk = source.index(TALK) + len(TALK)
    closing = closing_div(source, talk)
    pose = re.search(r'src="assets/presenter/([\w-]+)\.png"', source[talk:]).group(1)
    alternates = "".join(
        f'<div class="pose pose--swap" data-pose="{html.escape(name)}">'
        f'<img src="assets/presenter/{html.escape(name)}.png" alt="">'
        f'<div class="mouths">{mouth_patches(talking_pose)}</div></div>'
        for name, talking_pose in {p.pose: p for _, p in scene.poses if p.pose != pose}.items()
    )
    changes = html.escape(
        json.dumps([[at, p.pose] for at, p in scene.poses], separators=(",", ":"))
    )
    source = (
        f'{source[:talk]}<div class="pop"><div class="pose" data-pose="{html.escape(pose)}">'
        f"{source[talk:closing]}</div>{alternates}</div>{source[closing:]}"
    )
    return source.replace(" data-talking", f' data-talking data-poses="{changes}"', 1)


def mouth_patches(pose: Talking) -> str:
    """The mouth patches of a talking pose, each where its fit file puts it."""
    return "".join(
        f'<img data-viseme="{viseme}" src="{html.escape(f"{PRESENTER}/{mouth.src}")}"'
        f' style="{placed(mouth, pose)}" alt="">'
        for viseme, mouth in pose.mouths
    )


def placed(patch: Patch, pose: Talking) -> str:
    """The style that puts a patch where its fit file puts it, in fractions of the pose."""
    return (
        f"left:{share(patch.x, pose.width)};top:{share(patch.y, pose.height)};"
        f"width:{share(patch.w, pose.width)};height:{share(patch.h, pose.height)}"
    )


def share(value: float, whole: int) -> str:
    """`value` as a percentage of `whole`, to 3 decimals."""
    return f"{round(100 * value / whole, 3):g}%"


def closing_div(source: str, inside: int) -> int:
    """Where the <div> whose content starts at `inside` closes."""
    depth = 1
    for tag in re.finditer(r"<(/?)div\b", source[inside:]):
        depth += -1 if tag[1] else 1
        if not depth:
            return inside + tag.start()
    raise ValueError("unclosed <div>")


def blinking(source: str, scene: TalkingScene) -> str:
    """The talking presenter of the fragment with the eyelid patch of each pose she blinks in
    over that pose, before its mouths (in the `talk` wrapper, so it bobs with her; in the pose's
    own wrapper when she switches poses), where its fit file puts it; the blinks of the scene,
    each with its pose, in her data, for blink.js."""
    blink = scene.blink
    poses = {scene.pose.pose: scene.pose, **{p.pose: p for _, p in scene.poses}}
    for name, eyelids in blink.eyelids:
        layer = (
            f'<div class="eyelids" data-pose="{html.escape(name)}">'
            f'<img src="{html.escape(f"{PRESENTER}/{eyelids.src}")}"'
            f' style="{placed(eyelids, poses[name])}" alt="">'
            "</div>"
        )
        pose = source.find(f'data-pose="{html.escape(name)}">')
        mouths = source.index('<div class="mouths">', max(pose, 0))
        source = source[:mouths] + layer + source[mouths:]
    times = html.escape(json.dumps(blink.times, separators=(",", ":")))
    data = f' data-blinks="{times}" data-blink="{blink.duration:g}"'
    return source.replace(" data-talking", " data-talking" + data, 1)


def with_assets(page: str, name: str) -> str:
    """The page with the style and the script of a part of the talking presenter (`name`.css and
    `name`.js of the reel format) at the top of the styles and the scripts of the blocks."""
    reel = pages("reel")
    styles = textwrap.indent((reel / f"{name}.css").read_text(), "      ")
    script = textwrap.indent((reel / f"{name}.js").read_text(), "      ")
    return page.replace(STYLES, STYLES + styles, 1).replace(SCRIPTS, SCRIPTS + script, 1)


@dataclass(frozen=True)
class Clip:
    """A sound of the Scene Plan as HyperFrames mixes it: on its track and, if it has one, with
    the id the HyperFrames app gave its element."""

    sound: Sound
    track: int
    hf_id: str | None = None


def mixing(block: Block, sound: Sound) -> tuple[int, str | None]:
    """The track and the element id of a sound of `block` (track_of); stops if it has none."""
    found = track_of(block, sound)
    if found is None:
        sys.exit(untracked(block, sound))
    return found


def track_of(block: Block, sound: Sound) -> tuple[int, str | None] | None:
    """The track and the element id of a sound of `block`, from the reel.json of the block:
    `{"sounds": {"<id>": {"track": 5, "hf_id": "hf-1tf1"}}}`, the id optional; None if the sound
    has no track there."""
    found = json.loads(template(block, "reel", "json") or "{}").get("sounds", {}).get(sound.id)
    if not isinstance(found, dict) or not isinstance(found.get("track"), int):
        return None
    return found["track"], found.get("hf_id")


def untracked(block: Block, sound: Sound) -> str:
    """The line that says a sound of `block` has no track in its reel.json."""
    file = block.templates(HyperFrames.name) / "reel.json"
    return f"{file}: the sound «{sound.id}» has no HyperFrames track (sounds.<id>.track)"


def clip(mixed: Clip) -> str:
    """A sound of the Scene Plan as a HyperFrames clip: an <audio> at its time, on its track."""
    sound = mixed.sound
    hf_id = f'data-hf-id="{mixed.hf_id}" ' if mixed.hf_id else ""
    fades = "".join(
        f' data-fade-{name}="{seconds:g}"'
        for name, seconds in (("in", sound.fade_in), ("out", sound.fade_out))
        if seconds is not None
    )
    return (
        f'<audio {hf_id}id="{html.escape(sound.id)}" class="clip" data-start="{sound.at:g}"'
        f' data-duration="{sound.seconds:g}" data-track-index="{mixed.track}"'
        f' src="{html.escape(sound.src)}" data-volume="{sound.volume:g}"{fades}></audio>\n'
    )


def blocks_of(slides: list[dict]) -> list[Block]:
    """The blocks of the slides, once each, in the order they appear."""
    return [CATALOG[name] for name in dict.fromkeys(slide["kind"] for slide in slides)]


def part(slide: dict, format: str) -> str:
    """The fragment of the block of the slide, with the presenter poses of the brand pack."""
    return staged(template(CATALOG[slide["kind"]], format, "html"), brand.current().presenter)


def uses_three(post: dict) -> bool:
    """Whether a slide of the post is a 3D scene (blocks/scene3d)."""
    return any(slide.get("kind") == "scene3d" for slide in post.get("slides", []))


def staged_three(project: Path, post: dict) -> None:
    """The Three.js models of the brand pack in the project's assets/three, for a post with a 3D
    scene: the library, the runtime of the engine and the folder of the models (brand/), without
    node_modules and hidden files. Without a 3D scene nothing is staged and a previous copy goes.
    """
    target = project / THREE_ASSETS
    shutil.rmtree(target, ignore_errors=True)
    models = brand.current().three
    if models is None or not uses_three(post):
        return
    shutil.copytree(models.folder, target / "brand", ignore=shutil.ignore_patterns(*three.SKIPPED))
    shutil.copy(models.library, target / "three.module.js")
    shutil.copy(three.RUNTIME, target / "runtime.mjs")


def with_three(source: str) -> str:
    """The page with the import map of the models and the runtime that draws them, before its
    </head> and its </body>: only for a page with a 3D scene, so a 2D page stays as it was. A
    classic script registers the promise HyperFrames waits for (buildReady) before any frame,
    and the runtime keeps it once every scene is drawn."""
    models = brand.current().three
    imports = {"three": f"./{THREE_ASSETS}/three.module.js"} | {
        name: f"./{THREE_ASSETS}/brand/{file}" for name, file in models.imports.items()
    }
    head = (
        '    <script type="importmap">'
        + json.dumps({"imports": imports}).replace("<", "\\u003c")
        + "</script>\n"
        "    <script>\n"
        "      window.__hf = window.__hf || {};\n"
        "      window.__hf.buildReady = window.__hf.buildReady || {};\n"
        "      window.__hf.buildReady.reelforgeThree = new Promise(\n"
        "        (resolve) => (window.__reelforgeThreeReady = resolve)\n"
        "      );\n"
        "    </script>\n"
    )
    body = f'    <script type="module" src="./{THREE_ASSETS}/runtime.mjs"></script>\n'
    return source.replace("</head>", head + "  </head>", 1).replace(
        "</body>", body + "  </body>", 1
    )


def assemble(format: str, used: list[Block], parts: list[str], page: str | None = None) -> str:
    """The page of the format with the fragments of the slides in their place and, once per
    block, its CSS inside :where([data-block="…"]) (its rules hold only in its slides, with their
    specificity) and its script; then the fonts and the logo of the brand pack (without a mark,
    not even its hidden <svg>) and, in every block, the brand slot. The fixed texts of the page
    (its `lang`) in the content language."""
    page = localized(page or (pages(format) / "index.html").read_text())
    styles = "".join(
        textwrap.indent(
            f':where([data-block="{block.name}"]) {{\n'
            + textwrap.indent(template(block, format, "css"), "  ")
            + "}\n",
            "      ",
        )
        for block in used
        if template(block, format, "css")
    )
    scripts = "".join(textwrap.indent(template(block, format, "js"), "      ") for block in used)
    shown = "".join(textwrap.indent(source, "      ") for source in parts)
    pack = brand.current()
    page = pack.unmarked(page)
    source = (
        page.replace(STYLES, STYLES + styles, 1)
        .replace(PARTS, PARTS + shown, 1)
        .replace(SCRIPTS, SCRIPTS + scripts, 1)
        .replace(FONTS, textwrap.indent(font_faces(pack), "      "), 1)
        .replace(SYMBOL, textwrap.indent(pack.symbol, "      "), 1)
    )
    for header in HEADERS:
        source = source.replace(header, pack.header)
    if any(block.name == "scene3d" for block in used) and pack.three is not None:
        source = with_three(source)
    return source


def with_variables(source: str, used: list[Block], post: dict) -> str:
    """The composition variables of the blocks with the values of the post (those the post does
    not have, the tags, keep the sample value, in the content language), in the attribute of the
    page and in the elements that show them (data-var-text)."""
    variables = {}
    for block in used:
        for variable in block.variables:
            variables.setdefault(
                variable["id"],
                dict(
                    variable,
                    label=localized(variable["label"]),
                    default=localized(variable["default"]),
                ),
            )
    for variable in variables.values():
        variable["default"] = value = post.get(variable["id"], variable["default"])
        shown = re.compile(rf'(data-var-text="{re.escape(variable["id"])}"[^>]*>)[^<]*(<)')
        text = html.escape(value, quote=False)
        source = shown.sub(lambda m, text=text: f"{m[1]}{text}{m[2]}", source)
    attribute = html.escape(json.dumps(list(variables.values()), ensure_ascii=False), quote=True)
    return VARIABLES.sub(lambda _: f"data-composition-variables='{attribute}'", source, count=1)


def numbered(source: str, planned: CarouselSlide, total: int) -> str:
    """The fragment of a slide at its start in the Scene Plan, with its number «n/N»."""
    source = SECTION_START.sub(lambda m: f"{m[1]}{planned.start:g}{m[2]}", source, count=1)
    return COUNT.sub(lambda m: f"{m[1]}{planned.number}/{total}{m[2]}", source, count=1)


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


PREVIEW_SIZE = 1080
PREVIEW_PAGE = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <script src="{gsap}"></script>
    <style>
      html, body {{ margin: 0; background: transparent; }}
      #root {{ position: absolute; inset: 0; }}
      canvas {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="1"
      data-width="{size}" data-height="{size}">
      <canvas data-scene="{scene}"></canvas>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines['main'] = gsap.timeline({{ paused: true }}).set({{}}, {{}}, 1);
    </script>
  </body>
</html>
"""


def three_preview(project: Path, model: str, controls: dict) -> Path:
    """A still of one model of the brand pack with `controls` (the catalog's defaults for the
    others), centred on a transparent square of PREVIEW_SIZE pixels: the page goes into `project`
    with the staged models, and the PNG is returned. The controls must already be checked."""
    shutil.rmtree(project, ignore_errors=True)
    project.mkdir(parents=True)
    for name in PROJECT_FILES:
        shutil.copy(pages("carousel") / name, project / name)
    slide = {"kind": "scene3d", "instances": [{"id": model, "model": model, "controls": controls}]}
    staged_three(project, {"slides": [slide]})
    data = scene_data(slide, "carousel")
    page = PREVIEW_PAGE.format(
        gsap=GSAP_URL,
        size=PREVIEW_SIZE,
        scene=html.escape(json.dumps(data, ensure_ascii=False), quote=True),
    )
    _write_page(project, with_three(page))
    output = project / ".hyperframes/preview"
    hyperframes(project, "snapshot", "--at", "0.5", "--no-end", "--output", str(output))
    found = sorted(output.glob("frame-*.png"))
    if not found:
        sys.exit(f"{project}: HyperFrames wrote no preview")
    return found[0]
