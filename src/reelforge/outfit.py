"""Una tantum: le pose di un outfit della presentatrice da un foglio di ChatGPT. Vuole magick,
uvx (per rembg), numpy e Pillow, che il resto di build.py non usa."""

import shutil
import subprocess
import tempfile
from collections import deque
from pathlib import Path

from .presenter import POSES, PRESENTER


def outfit(sheet: Path, name: str) -> None:
    """Dal foglio di ChatGPT (3×2, le pose nell'ordine di POSES, sfondo bianco) le sei pose
    dell'outfit, scontornate con rembg e il modello per i personaggi illustrati. Il foglio resta
    nella cartella dell'outfit, per rifarle."""
    target = PRESENTER / name
    with tempfile.TemporaryDirectory() as tmp:
        tiles, cut = Path(tmp) / "tiles", Path(tmp) / "cut"
        tiles.mkdir()
        subprocess.run(
            ["magick", str(sheet), "-crop", "3x2@", "+repage", str(tiles / "%d.png")], check=True
        )
        subprocess.run(
            [
                *("uvx", "--python", "3.12", "--from", "rembg[cpu,cli]", "rembg"),
                *("p", "-m", "isnet-anime", str(tiles), str(cut)),
            ],
            check=True,
        )
        target.mkdir(parents=True, exist_ok=True)
        for n, pose in enumerate(POSES):
            drop_strays(cut / f"{n}.png")
            subprocess.run(
                ["magick", str(cut / f"{n}.png"), "-trim", "+repage", str(target / f"{pose}.png")],
                check=True,
            )
    if sheet.resolve() != (target / f"foglio{sheet.suffix}").resolve():
        shutil.copy(sheet, target / f"foglio{sheet.suffix}")
    print(target)


def drop_strays(png: Path) -> None:
    """Toglie dalla cella i pezzi delle pose vicine che ci sconfinano: i pezzi che toccano il
    bordo, tranne il più grande, che è la posa della cella (i suoi capelli o un pugno possono
    toccare il bordo anche loro). I pezzi staccati all'interno, come i segni del saluto,
    restano."""
    import numpy as np  # solo per i fogli: build.py resta senza dipendenze per il resto
    from PIL import Image

    pixels = np.array(Image.open(png).convert("RGBA"))
    solid = pixels[..., 3] > 0
    h, w = solid.shape
    label = np.zeros((h, w), int)
    pieces = []  # (pixel, tocca il bordo)
    for start in zip(*np.nonzero(solid), strict=True):
        if label[start]:
            continue
        label[start] = len(pieces) + 1
        queue, piece, edge = deque([start]), [], False
        while queue:
            y, x = queue.popleft()
            piece.append((y, x))
            edge = edge or y in (0, h - 1) or x in (0, w - 1)
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and solid[ny, nx] and not label[ny, nx]:
                    label[ny, nx] = len(pieces) + 1
                    queue.append((ny, nx))
        pieces.append((piece, edge))
    biggest = max(range(len(pieces)), key=lambda n: len(pieces[n][0]), default=None)
    for n, (piece, edge) in enumerate(pieces):
        if edge and n != biggest:
            ys, xs = np.array(piece).T
            pixels[ys, xs, 3] = 0
    Image.fromarray(pixels).save(png)
