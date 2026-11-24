"""Da copy.json ai progetti HyperFrames in out/<cf>/, uno per formato (fill), poi il reel in MP4,
le slide in JPEG e la didascalia (render); l'anteprima dei modelli dai loro esempi (sync)."""

import json
import math
import shutil
import subprocess
import sys
from collections.abc import Collection
from pathlib import Path

from reelforge.blocks import CATALOG, ILLUSTRATIONS

from . import brand, compose, loudness, motion, paths
from .assets import music, sync
from .content import composed
from .models import Model, all_models, model_of
from .paths import FORMATS, PREVIEW
from .presenter import dress, pose

# I due formati di un post, il carosello per primo e poi il reel: un progetto ciascuno.
CAROUSEL, REEL = "carousel", "reel"
# I pezzi di una resa: i due formati e la didascalia; `render <cf> <pezzo>` ne rifà uno solo.
CAPTION = "caption"
PARTS = {"reel": REEL, "carosello": CAROUSEL, "didascalia": CAPTION}
# I file di HyperFrames di un formato, copiati nel progetto; la pagina la scrive compose.
PROJECT_FILES = ("hyperframes.json", "meta.json", "package.json")


def _folders(content: Path | None, out: Path | None) -> tuple[Path, Path]:
    """Contenuti e rese scelti o, senza, quelli del progetto."""
    return (
        paths.CONTENT if content is None else content,
        paths.OUT if out is None else out,
    )


def prepare(cf: str, content: Path | None = None, out: Path | None = None) -> None:
    """Il post di content/<cf>/ nei suoi due formati, in out/<cf>/carousel/ e out/<cf>/reel/:
    i blocchi che sceglie il suo modello, coi testi composti; una prova legge e scrive tutto in
    examples/<nome>/. Senza cartelle, quelle del progetto (reelforge.toml)."""
    content, out = _folders(content, out)
    post = composed(cf, content)
    model = model_of(post)
    # Senza presentatrice nel brand pack i blocchi la tolgono (presenter.staged).
    presenter = brand.current().presenter
    for format, slides in ((CAROUSEL, model.carousel(post)), (REEL, model.reel(post))):
        project = out / cf / format
        project.mkdir(parents=True, exist_ok=True)
        for name in PROJECT_FILES:
            shutil.copy(FORMATS / format / name, project / name)
        # La copertina: la grafica del brand pack, se ne ha una (assets.sync).
        sync(project, post, cf, content)
        if presenter:
            # Le pose dei ruoli dei blocchi e quelle che scelgono le slide.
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
            # Le illustrazioni approvate stanno accanto a copy.json (content.composed).
            illustrations = project / ILLUSTRATIONS
            shutil.rmtree(illustrations, ignore_errors=True)
            if post["images"]:
                illustrations.mkdir(parents=True)
            for image in post["images"]:
                shutil.copy(image, illustrations / image.name)
        if format == CAROUSEL:
            compose.carousel(project, post, slides)
        else:
            music(project, cf, math.ceil(compose.reel(project, post, slides, model)))
        print(project)


def examples_of(model: Model) -> Path:
    """La cartella col post d'esempio di `model`, in <cartella>/<modello>/: quella del brand pack
    (`[models].examples`) se lo ha, se no quella del motore (reelforge/examples/)."""
    folder = brand.current().examples
    if folder and (folder / model.name).is_dir():
        return folder
    return PREVIEW


def preview() -> None:
    """L'anteprima dei modelli: un post d'esempio per modello, con tutti i blocchi del catalogo,
    nei due formati in out/anteprima/<modello>/, da aprire con `npx hyperframes preview`."""
    for model in all_models():
        prepare(model.name, examples_of(model), paths.OUT / "anteprima")


def hyperframes(project: Path, *args: str) -> None:
    subprocess.run(
        ["npx", "--yes", "hyperframes", *args], cwd=project, check=True, capture_output=True
    )


def layout_problems(report: dict) -> list[str]:
    """I testi tagliati o fuori posto che il controllo di HyperFrames segnala come avvisi, non
    solo come errori: per esempio la card del reel di una spiegazione che non sta nella sua fascia,
    sopra la presentatrice. Gli `info` sono gli ingressi animati, che passano."""
    return [
        f"{finding['time']:.1f} s, {finding.get('selector', '')}: {finding['message']}"
        for finding in report.get("layout", {}).get("findings", [])
        if finding["severity"] in ("warning", "error")
    ]


def clear_slides(folder: Path) -> None:
    """Toglie le slide della resa di prima: se il post ne ha meno, quelle in più resterebbero, e la
    coda carica tutte le post-N.jpg della cartella."""
    for slide in folder.glob("post-*.jpg"):
        slide.unlink()


def render(
    cf: str,
    content: Path | None = None,
    out: Path | None = None,
    parts: Collection[str] = PARTS.values(),
) -> None:
    """Il reel in MP4, le slide in JPEG (l'API di Instagram vuole JPEG) e la didascalia, o solo i
    pezzi in `parts`: gli altri file della resa di prima restano."""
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
    """Il controllo di HyperFrames, e i testi tagliati che segnala solo come avvisi."""
    done = subprocess.run(
        ["npx", "--yes", "hyperframes", "check", "--json"],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        sys.exit(f"{label}: il controllo di HyperFrames non passa (.hyperframes/artifacts/checks/)")
    problems = layout_problems(json.loads(done.stdout))
    if problems:
        sys.exit(f"{label}: qualcosa esce dal suo riquadro\n" + "\n".join(problems))


def render_reel(project: Path, target: Path, label: str) -> None:
    """Il reel in MP4, portato al livello dei social; si ferma se resta fuori livello o è lento."""
    hyperframes(project, "render", "--output", str(target))
    level = loudness.problems(loudness.normalize(target))
    if level:
        sys.exit(f"{label}: audio fuori livello (reelforge/loudness.py)\n" + "\n".join(level))
    slow = motion.problems(motion.motion(target))
    if slow:
        sys.exit(f"{label}: troppo lento (reelforge/motion.py)\n" + "\n".join(slow))


def slides(folder: Path) -> None:
    """Le slide del carosello in JPEG, al posto di quelle di prima."""
    carousel = folder / CAROUSEL
    # Una slide al secondo: si fotografa a metà di ognuna.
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
