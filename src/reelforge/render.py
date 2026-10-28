"""Da copy.json ai progetti HyperFrames in out/<cf>/ (fill), poi il reel in MP4, le slide in JPEG
e la didascalia (render)."""

import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

from . import motion
from .assets import music, sync
from .compose import ILLUSTRATIONS, ROOT_DURATION, compose, explain, explain_reel, fill, fit_reel
from .content import EXPLAINER, EXPLAINERS, composed, first_scene, templates_of
from .cover import variant_index
from .paths import CONTENT, OUT, TEMPLATES
from .presenter import BASE_OUTFIT, FIXED_POSES, POSES, dress


def prepare(cf: str, content: Path = CONTENT, out: Path = OUT) -> None:
    """Copia i modelli del post in out/<cf>/ e ci scrive i testi composti da content/<cf>/; una
    prova legge e scrive tutto in examples/<nome>/."""
    post = composed(cf, content)
    for kind in templates_of(post):
        template = TEMPLATES / kind
        project = out / cf / kind
        shutil.copytree(
            template,
            project,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(".hyperframes"),
        )
        if kind in EXPLAINERS:
            sync(project, None, [], post["hook_text"])
            poses = FIXED_POSES + tuple(slide["pose"] for slide in post["slides"])
            dress(project, post.get("outfit", BASE_OUTFIT), poses)
            illustrations = project / ILLUSTRATIONS
            shutil.rmtree(illustrations, ignore_errors=True)
            if post["images"]:
                illustrations.mkdir(parents=True)
            for image in post["images"]:
                shutil.copy(image, illustrations / image.name)
            fill(project, post, [])
            if kind == EXPLAINER:
                explain(project, post["slides"])
            else:
                music(project, cf, explain_reel(project, post["slides"], first_scene(post)))
            print(project)
            continue
        sync(
            project,
            post["region_key"],
            post["points"],
            post["hook_text"],
            variant_index(cf, post["region_key"]),
        )
        fill(project, post, post["points"])
        # Dopo fill, che sostituisce i valori d'esempio delle variabili in tutta la pagina:
        # un testo di una slide uguale a uno di questi (l'emoji 🚲) resterebbe cambiato.
        if kind == "post":
            compose(project, post["slides"], post["photos"])
        if kind == "reel":
            dress(project, post.get("outfit", BASE_OUTFIT), POSES)
            who = f"{post['name']} {post['what']}"
            music(project, cf, math.ceil(fit_reel(project, first_scene(post), who)))
        print(project)


def hyperframes(project: Path, *args: str) -> None:
    subprocess.run(
        ["npx", "--yes", "hyperframes", *args], cwd=project, check=True, capture_output=True
    )


def layout_problems(report: dict) -> list[str]:
    """I testi tagliati o fuori posto che il controllo di HyperFrames segnala come avvisi, non
    solo come errori: per esempio la card del reel di una spiegazione che non sta nella sua band,
    sopra la presentatrice. Gli `info` sono gli ingressi animati, che passano."""
    return [
        f"{finding['time']:.1f} s, {finding.get('selector', '')}: {finding['message']}"
        for finding in report.get("layout", {}).get("findings", [])
        if finding["severity"] in ("warning", "error")
    ]


def render(cf: str, content: Path = CONTENT, out: Path = OUT) -> None:
    """Il reel in MP4, le slide in JPEG (l'API di Instagram vuole JPEG) e la didascalia."""
    folder = out / cf
    post = composed(cf, content)
    kinds = templates_of(post)
    for kind in kinds:
        check = subprocess.run(
            ["npx", "--yes", "hyperframes", "check", "--json"],
            cwd=folder / kind,
            capture_output=True,
            text=True,
            check=False,
        )
        if check.returncode != 0:
            sys.exit(
                f"{cf}/{kind}: il controllo di HyperFrames non passa "
                "(vedi .hyperframes/artifacts/checks/)"
            )
        problems = layout_problems(json.loads(check.stdout))
        if problems:
            sys.exit(f"{cf}/{kind}: qualcosa esce dal suo riquadro\n" + "\n".join(problems))
    carousel, reel = (folder / kind for kind in kinds)
    hyperframes(reel, "render", "--output", str(folder / "reel.mp4"))
    slow = motion.problems(motion.motion(folder / "reel.mp4"))
    if slow:
        sys.exit(f"{cf}/reel: troppo lento (auxio_social/motion.py)\n" + "\n".join(slow))
    # Una slide al secondo: si fotografa a metà di ognuna.
    seconds = int(ROOT_DURATION.search((carousel / "index.html").read_text())[2])
    snapshots = carousel / ".hyperframes/slides"
    times = ",".join(f"{n + 0.5}" for n in range(seconds))
    hyperframes(carousel, "snapshot", "--at", times, "--no-end", "--output", str(snapshots))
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
    (folder / "caption.txt").write_text(post["caption"] + "\n")
