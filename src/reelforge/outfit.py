"""Una tantum: le pose o le espressioni di un outfit della presentatrice da un foglio di ChatGPT.
Vuole magick, uvx (per rembg), numpy e Pillow, che il resto di build.py non usa."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import brand
from .brand import Presenter

# Un pixel più scuro di così (in percento del bianco) è inchiostro: il resto è lo sfondo.
INK = 94
# Il bianco attorno a ogni figura ritagliata, e quanto si allargano i pezzi delle altre figure
# prima di imbiancarli, per non lasciarne il bordo sfumato.
MARGIN = 12
FRINGE = 2


def outfit(sheet: Path, name: str) -> None:
    """Le sei pose dell'outfit dal suo foglio, che resta nella cartella come `foglio.*`."""
    presenter = required()
    cut(sheet, presenter.folder / name, presenter.poses, "foglio")


def expressions(sheet: Path, name: str, number: int) -> None:
    """Le sei espressioni a mezzo busto del foglio `number` (EXPRESSION_SHEETS, da 1), che resta
    nella cartella dell'outfit come `espressioni-<number>.*`."""
    presenter = required()
    if not 1 <= number <= len(presenter.expression_sheets):
        sys.exit(f"il brand pack ha {len(presenter.expression_sheets)} fogli di espressioni")
    sheets = presenter.expression_sheets
    cut(sheet, presenter.folder / name, sheets[number - 1], f"espressioni-{number}")


def required() -> Presenter:
    """La presentatrice del brand pack; si ferma se non ne ha una."""
    presenter = brand.current().presenter
    if presenter is None:
        sys.exit("il brand pack non ha la presentatrice ([presenter] in brand.toml)")
    return presenter


def cut(sheet: Path, target: Path, names: tuple[str, ...], keep: str) -> None:
    """Dal foglio di ChatGPT (3×2, le figure nell'ordine di `names`, sfondo bianco) le sei
    figure, scontornate con rembg e il modello per i personaggi illustrati. Il foglio resta nella
    cartella come `<keep>.*`, per rifarle."""
    with tempfile.TemporaryDirectory() as tmp:
        tiles, cutout = Path(tmp) / "tiles", Path(tmp) / "cut"
        tiles.mkdir()
        pieces = split(sheet, tiles)
        subprocess.run(
            [
                *("uvx", "--python", "3.12", "--from", "rembg[cpu,cli]", "rembg"),
                *("p", "-m", "isnet-anime", str(tiles), str(cutout)),
            ],
            check=True,
        )
        target.mkdir(parents=True, exist_ok=True)
        for n, figure in enumerate(names):
            restore_marks(cutout / f"{n}.png", tiles / f"{n}.png", pieces[n])
            subprocess.run(
                [
                    "magick",
                    str(cutout / f"{n}.png"),
                    "-trim",
                    "+repage",
                    str(target / f"{figure}.png"),
                ],
                check=True,
            )
    if sheet.resolve() != (target / f"{keep}{sheet.suffix}").resolve():
        shutil.copy(sheet, target / f"{keep}{sheet.suffix}")
    print(target)


def split(sheet: Path, tiles: Path) -> list:
    """Le sei figure del foglio in `tiles/<n>.png`, ognuna ritagliata dal suo contorno e non dalla
    cella: una mano o un oggetto che passa il confine della cella accanto resta con la sua figura.
    Ogni pezzo d'inchiostro (le componenti connesse di magick) va alla cella del suo baricentro,
    quindi anche i segni staccati (un punto di domanda, una lampadina); nel ritaglio di una
    figura, i pezzi delle altre diventano bianchi. Restituisce, per ogni ritaglio, i suoi pezzi
    (il numero del pezzo per pixel, 0 fuori). Si ferma se una cella resta vuota: due figure che si
    toccano finiscono in una sola."""
    import numpy as np  # solo per i fogli: build.py resta senza dipendenze per il resto
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        mask, labelled = Path(tmp) / "mask.png", Path(tmp) / "labels.png"
        subprocess.run(
            [
                "magick",
                str(sheet),
                "-colorspace",
                "gray",
                "-threshold",
                f"{INK}%",
                "-negate",
                str(mask),
            ],
            check=True,
        )
        subprocess.run(
            ["magick", str(mask), "-connected-components", "8", "-depth", "16", str(labelled)],
            check=True,
        )
        ink = np.array(Image.open(mask).convert("L")) > 127
        labels = np.array(Image.open(labelled)).astype(np.int64)
    rgb = np.array(Image.open(sheet).convert("RGB"))
    h, w = labels.shape
    rows, cols = np.indices(labels.shape)
    flat = labels.ravel()
    count = np.maximum(np.bincount(flat), 1)
    centre_x = np.bincount(flat, cols.ravel()) / count
    centre_y = np.bincount(flat, rows.ravel()) / count
    cell_of = np.minimum(centre_y * 2 // h, 1).astype(int) * 3 + np.minimum(
        centre_x * 3 // w, 2
    ).astype(int)
    cells = np.where(ink, cell_of[labels], -1)
    pieces = []
    for n in range(6):
        mine = cells == n
        if not mine.any():
            raise SystemExit(f"{sheet}: la figura {n + 1} manca, o tocca quella accanto")
        ys, xs = np.nonzero(mine)
        top, bottom = max(ys.min() - MARGIN, 0), min(ys.max() + MARGIN + 1, h)
        left, right = max(xs.min() - MARGIN, 0), min(xs.max() + MARGIN + 1, w)
        others = grown((cells >= 0) & ~mine, FRINGE)[top:bottom, left:right]
        tile = rgb[top:bottom, left:right].copy()
        tile[others & ~mine[top:bottom, left:right]] = 255
        Image.fromarray(tile).save(tiles / f"{n}.png")
        pieces.append(np.where(mine, labels + 1, 0)[top:bottom, left:right])
    return pieces


def restore_marks(cutout: Path, tile: Path, pieces) -> None:
    """Rimette i segni staccati che rembg scarta perché non sono il personaggio (la lampadina, i
    cuori, un punto di domanda): ogni pezzo d'inchiostro della figura che rembg ha tolto quasi
    tutto torna opaco, coi colori del foglio e un pixel di bordo sfumato."""
    import numpy as np
    from PIL import Image

    rgba = np.array(Image.open(cutout).convert("RGBA"))
    rgb = np.array(Image.open(tile).convert("RGB"))
    kept = rgba[..., 3] > 127
    for piece in np.unique(pieces[pieces > 0]):
        mark = pieces == piece
        if kept[mark].mean() >= 0.5:
            continue
        edge = grown(mark, 1) & ~mark & ~kept
        rgba[mark, :3], rgba[mark, 3] = rgb[mark], 255
        soft = 255 - rgb[edge].min(axis=1)
        rgba[edge, :3], rgba[edge, 3] = rgb[edge], np.maximum(rgba[edge, 3], soft)
    Image.fromarray(rgba).save(cutout)


def grown(mask, pixels: int):
    """La maschera allargata di `pixels` in ogni direzione."""
    out = mask.copy()
    for _ in range(pixels):
        step = out.copy()
        step[1:] |= out[:-1]
        step[:-1] |= out[1:]
        step[:, 1:] |= out[:, :-1]
        step[:, :-1] |= out[:, 1:]
        out = step
    return out
