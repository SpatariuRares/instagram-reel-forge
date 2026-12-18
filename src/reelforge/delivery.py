"""The delivery of one post (`reelforge deliver`): its media checked and gathered in
<renders>/<post>/delivery/, ready to open or to hand over, with nothing published.

    delivery/
      slides/01.jpg … slides/NN.jpg   # the carousel, in order (an animated slide is NN.mp4)
      reel.mp4, image.jpg             # the other formats of the post, if it has them
      caption.txt
      preview.html                    # one self-contained page: every slide and the caption
      <post>.zip                      # all of the above

The render is reused when nothing it depends on changed: the post folder (texts, facts, logos),
the brand pack (tokens, fonts, assets, blocks, models), reelforge.toml, the engine templates and
the engine version (the source fingerprint), and the rendered files are intact (one hash per
format, in <renders>/<post>/delivery.json). Otherwise only the formats concerned are rendered
again: a changed source renders the whole post, a deleted or altered slide only the carousel.
The slides of the carousel are cached one by one in <renders>/<post>/carousel/.slides/
(render.py): a
render of the carousel takes again only the slides whose key changed. `force` renders everything,
the cached slides too. Before the delivery is declared ready, the slides are checked for
order, number and size against the template of the carousel."""

import base64
import hashlib
import html
import importlib.metadata
import json
import re
import shutil
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from . import brand, config, handoff, media_probe, paths, post_formats
from .content import composed

RECEIPT = "delivery.json"
# The cache of the carousel slides, one file per slide key, in the carousel project
# <renders>/<post>/carousel/.
SLIDE_CACHE = ".slides"
FOLDER = "delivery"
CAPTION = "caption"
# What a source fingerprint skips in a post folder: the record of the publication and the metrics
# change nothing in the render.
SKIPPED = {"publication.json", "insights.json", ".DS_Store"}
# The size of the composition of a template page (`data-width`, `data-height` of #root).
ROOT_SIZE = re.compile(r'id="root"[^>]*?data-width="(\d+)"[^>]*?data-height="(\d+)"', re.DOTALL)


class DeliveryError(Exception):
    """The delivery is not ready: the message lists why, one problem per line."""


def engine_version() -> str:
    try:
        return importlib.metadata.version("instagram-reel-forge")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _files(places: Iterable[Path | None]) -> list[Path]:
    found: set[Path] = set()
    for place in places:
        if place is None:
            continue
        if place.is_file():
            found.add(place.resolve())
        elif place.is_dir():
            found.update(
                path.resolve()
                for path in place.rglob("*")
                if path.is_file()
                and path.name not in SKIPPED
                and "__pycache__" not in path.parts
                and not any(part.startswith(".") for part in path.relative_to(place).parts)
            )
    return sorted(found)


def _digest(files: Iterable[Path], extra: str = "") -> str:
    total = hashlib.sha256(extra.encode())
    for path in files:
        total.update(str(path).encode() + b"\0")
        total.update(hashlib.sha256(path.read_bytes()).digest())
    return total.hexdigest()


def source_fingerprint(folder: Path, formats: tuple[str, ...]) -> str:
    """The fingerprint of what the render of the post in `folder` depends on."""
    return _digest(_files(_places(folder)), f"{engine_version()}|{','.join(formats)}")


def slide_fingerprint(folder: Path) -> str:
    """What every slide of the carousel depends on besides its own text: the source fingerprint
    without the post's copy.json (the texts go into each slide's key, render.slide_keys), with
    the engine's own code: a cached slide outlives renders, so an engine edited within one
    version must not serve it."""
    copy = (folder / "copy.json").resolve()
    files = [path for path in _files([*_places(folder), paths.PACKAGE]) if path != copy]
    return _digest(files, f"{engine_version()}|slides")


def _places(folder: Path) -> list[Path | None]:
    """The files and folders the render of the post in `folder` reads."""
    pack = brand.current()
    presenter = pack.presenter.folder if pack.presenter else None
    return [
        folder,
        pack.folder,
        pack.tokens,
        pack.mark,
        *(font.file for font in pack.fonts),
        pack.sfx,
        pack.music,
        presenter,
        pack.blocks,
        pack.models,
        *(asset.file for asset in pack.required_assets),
        # The Three.js models: the library and their folder, wherever the brand pack keeps them.
        *(pack.three.files() if pack.three else ()),
        config.project().root / config.FILE,
        paths.FORMATS,
        paths.PACKAGE / "blocks",
        paths.PACKAGE / "three",
        paths.ASSETS,
    ]


def media_of(out_folder: Path, formats: Iterable[str], slides: int) -> dict[str, list[Path]]:
    """The rendered files of each format of the post, and of the caption."""
    found = {CAPTION: [out_folder / "caption.txt"]}
    for format in formats:
        if format == "carousel":
            found[format] = [handoff.slide_path(out_folder, n) for n in range(1, slides + 1)]
        elif format == "reel":
            found[format] = [out_folder / "reel.mp4"]
        else:
            found[format] = [out_folder / "image.jpg"]
    return found


def media_hashes(media: dict[str, list[Path]]) -> dict[str, str | None]:
    """One hash per format of its files; None if one is missing or empty."""
    return {
        format: (
            _digest(files)
            if files and all(path.is_file() and path.stat().st_size for path in files)
            else None
        )
        for format, files in media.items()
    }


def jpeg_size(path: Path) -> tuple[int, int] | None:
    """The width and height of the JPEG `path`, from its frame header; None if it has none."""
    data = path.read_bytes()
    if data[:2] != b"\xff\xd8":
        return None
    at = 2
    while at + 4 <= len(data):
        if data[at] != 0xFF:
            return None
        marker = data[at + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            at += 2
            continue
        length = int.from_bytes(data[at + 2 : at + 4])
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if at + 9 > len(data):
                return None
            height = int.from_bytes(data[at + 5 : at + 7])
            width = int.from_bytes(data[at + 7 : at + 9])
            return width, height
        at += 2 + length
    return None


def template_size(out_folder: Path) -> tuple[int, int] | None:
    """The size of the carousel slides by its template: the filled project, or the engine page."""
    for page in (
        out_folder / "carousel/index.html",
        paths.FORMATS / "carousel/hyperframes/index.html",
    ):
        if page.is_file() and (match := ROOT_SIZE.search(page.read_text())):
            return int(match[1]), int(match[2])
    return None


def slide_problems(out_folder: Path, count: int) -> list[str]:
    """Order, number and size of the slides against the template of the carousel."""
    problems = handoff.carousel_problems(out_folder, count)
    if problems:
        return problems
    size = template_size(out_folder)
    if size is None:
        return ["carousel: the size of the template cannot be read"]
    for number in range(1, count + 1):
        path = handoff.slide_path(out_folder, number)
        animated = path.suffix == ".mp4"
        found = media_probe.video_size(path) if animated else jpeg_size(path)
        if found is None:
            kind = "an MP4 video" if animated else "a JPEG"
            problems.append(f"carousel: slide {number} is not {kind} ({path.resolve()})")
        elif found != size:
            problems.append(
                f"carousel: slide {number} is {found[0]}×{found[1]}, the template is "
                f"{size[0]}×{size[1]} ({path.resolve()})"
            )
    return problems


def _preview(target: Path, name: str, slides: list[Path], caption: str, others: list[Path]):
    figures = "\n".join(
        "<figure>"
        + (
            f'<video controls loop muted playsinline src="slides/{path.name}"></video>'
            if path.suffix == ".mp4"
            else f'<img alt="Slide {n}" src="data:image/jpeg;base64,'
            f'{base64.b64encode(path.read_bytes()).decode()}">'
        )
        + f"<figcaption>{n}</figcaption></figure>"
        for n, path in enumerate(slides, 1)
    )
    media = "\n".join(
        f'<video controls src="{path.name}"></video>'
        if path.suffix == ".mp4"
        else f'<img alt="{path.name}" src="data:image/jpeg;base64,'
        f'{base64.b64encode(path.read_bytes()).decode()}">'
        for path in others
    )
    target.write_text(
        '<!doctype html>\n<html><head><meta charset="utf-8">'
        f"<title>{html.escape(name)}</title><style>"
        "body{font-family:system-ui,sans-serif;margin:24px;background:#f4f4f4}"
        ".grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}"
        "img,video{width:100%;display:block;border-radius:6px}figure{margin:0}"
        "figcaption{text-align:center;color:#555}pre{white-space:pre-wrap;background:#fff;"
        "padding:16px;border-radius:6px}</style></head><body>"
        f'<h1>{html.escape(name)}</h1><div class="grid">{figures}{media}</div>'
        f"<h2>Caption</h2><pre>{html.escape(caption)}</pre></body></html>\n"
    )


@dataclass(frozen=True)
class Delivery:
    post: str
    folder: Path
    rendered: tuple[str, ...]
    files: dict

    def as_dict(self) -> dict:
        return {
            "post": self.post,
            "ready": True,
            "reused": not self.rendered,
            "rendered": list(self.rendered),
            "folder": str(self.folder),
            **self.files,
        }

    def text(self) -> str:
        how = (
            "render reused" if not self.rendered else f"rendered again: {', '.join(self.rendered)}"
        )
        lines = [f"{self.post}: delivery ready ({how})", f"folder: {self.folder}"]
        if self.files["slides"]:
            lines.append(f"slides: {len(self.files['slides'])}")
        return "\n".join([*lines, f"preview: {self.files['preview']}", f"zip: {self.files['zip']}"])


def deliver(
    cf: str,
    content: Path,
    out: Path,
    *,
    render: Callable[[tuple[str, ...]], None],
    force: bool = False,
) -> Delivery:
    """Delivers post `cf`: renders again, with `render(formats)` (formats and `caption`), what
    changed or is missing, checks the result and packs it. Stops with DeliveryError."""
    post = composed(cf, content)
    formats = post_formats.required(cf, content)
    folder = paths.post_folder(cf, content)
    out_folder = out / cf
    receipt_file = out_folder / RECEIPT
    previous = json.loads(receipt_file.read_text()) if receipt_file.is_file() else {}
    source = source_fingerprint(folder, formats)

    def slides() -> int:
        return len(
            handoff.build(cf, post, content, out_folder, formats=formats)["creative"]["slides"]
        )

    count = slides()
    hashes = media_hashes(media_of(out_folder, formats, count))
    if force:
        shutil.rmtree(out_folder / "carousel" / SLIDE_CACHE, ignore_errors=True)
    if force or previous.get("source") != source:
        stale = (*formats, CAPTION)
    else:
        known = previous.get("media", {})
        stale = tuple(
            part
            for part in (*formats, CAPTION)
            if hashes[part] is None or hashes[part] != known.get(part)
        )
    if "carousel" in formats and not stale and slide_problems(out_folder, count):
        stale = ("carousel",)
    if stale:
        render(stale)
        hashes = media_hashes(media_of(out_folder, formats, count))
    item = handoff.inspect(cf, content, out)
    problems = list(item["problems"]) + [
        f"{piece}: missing in {out_folder.resolve()}"
        for piece in item["missing"]
        if piece != "carousel" or not item["problems"]
    ]
    if "carousel" in formats and "carousel" not in item["missing"]:
        problems += slide_problems(out_folder, count)
    if problems:
        raise DeliveryError("\n".join(problems))
    receipt_file.write_text(
        json.dumps({"engine": engine_version(), "source": source, "media": hashes}, indent=2) + "\n"
    )
    return Delivery(cf, *_pack(cf, out_folder, formats, count, stale))


def _pack(
    cf: str, out_folder: Path, formats: tuple[str, ...], count: int, stale: tuple[str, ...]
) -> tuple[Path, tuple[str, ...], dict]:
    target = (out_folder / FOLDER).resolve()
    if target.exists():
        shutil.rmtree(target)
    (target / "slides").mkdir(parents=True)
    width = max(2, len(str(count)))
    slides = []
    if "carousel" in formats:
        for n in range(1, count + 1):
            source = handoff.slide_path(out_folder, n)
            copy = target / "slides" / f"{n:0{width}}{source.suffix}"
            shutil.copyfile(source, copy)
            slides.append(copy)
    else:
        (target / "slides").rmdir()
    others = []
    for format, name in (("reel", "reel.mp4"), ("image", "image.jpg")):
        if format in formats:
            shutil.copyfile(out_folder / name, target / name)
            others.append(target / name)
    caption = target / "caption.txt"
    shutil.copyfile(out_folder / "caption.txt", caption)
    preview = target / "preview.html"
    _preview(preview, cf, slides, caption.read_text(), others)
    archive = target / f"{cf}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in [*slides, *others, caption, preview]:
            bundle.write(path, str(path.relative_to(target)))
    files = {
        "slides": [str(path) for path in slides],
        "reel": str(target / "reel.mp4") if "reel" in formats else None,
        "image": str(target / "image.jpg") if "image" in formats else None,
        "caption": str(caption),
        "preview": str(preview),
        "zip": str(archive),
    }
    listed = [*files["slides"], files["caption"], files["preview"], files["zip"]]
    listed += [files[key] for key in ("reel", "image") if files[key]]
    if missing := [path for path in listed if not Path(path).is_file()]:
        raise DeliveryError("\n".join(f"not written: {path}" for path in missing))
    return target, tuple(stale), files
