"""Le immagini della pagina (i fogli della presentatrice, le illustrazioni delle spiegazioni)
generate con Codex, collegato all'account ChatGPT dell'utente: niente API a pagamento
(docs/plans/auxio-immagini.md). Il solo modulo che lancia `codex`."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from . import brand

SHEETS, MEMES, ILLUSTRATIONS = "fogli", "meme", "illustrazioni"
KINDS = (SHEETS, MEMES, ILLUSTRATIONS)
# Un'immagine richiede circa un minuto e mezzo: oltre i dieci, Codex è fermo.
TIMEOUT = 600
# Il file che Codex copia nella sua cartella di lavoro, una per immagine.
DRAWN = "image.png"
# Il nome del file nella cartella del suo tipo, controllato prima di spendere la quota.
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
# Le chiavi che `codex exec` userebbe al posto del login ChatGPT, pagando ogni immagine.
API_KEYS = ("OPENAI_API_KEY", "CODEX_API_KEY")
LOGGED_IN = "Logged in using ChatGPT"
# Lo stile delle illustrazioni: il tratto della presentatrice (il suo foglio va allegato solo per
# quello), nessuna persona, niente scritte né marchi, e il fondo bianco della card che le ospita.
# Un disegno è un asset della libreria, non di un post solo: mostra il concetto, e il testo del
# post lo mette la card.
ILLUSTRATION_STYLE = (
    "The attached image is ONLY a reference for the drawing style: modern flat 2D illustration, "
    "bold clean black outlines, simple cel shading with at most one shadow tone, crisp vector "
    "look. Do NOT draw the character from the reference, and draw no people at all. No text, no "
    "letters, no numbers, no logos, no brand marks. Square image, one centered illustration with "
    "generous empty margin around it, on a plain pure white background. Do not use lime or "
    "yellow-green. It is a reusable stock asset: draw the general idea, with no detail tied to "
    "one specific date, event or post.\n\nSUBJECT: "
)


def drafts() -> Path:
    """Dove vanno le immagini: solo bozze, una cartella per tipo, mai direttamente tra gli asset,
    le pose o il contenuto, dove si copiano solo dopo l'approvazione (README, «Le
    illustrazioni»). Le altre cartelle di bozze/ (riferimenti/, prompt/) le riempie chi lavora a
    mano. È nella cartella della presentatrice del brand pack o, senza, nel brand pack; si legge
    quando serve, non all'import."""
    pack = brand.current()
    return (pack.presenter.folder if pack.presenter else pack.folder) / "bozze"


def illustration(name: str, subject: str, out: Path | None = None) -> Path:
    """L'illustrazione di una slide della spiegazione, nello stile della presentatrice (il suo
    foglio), tra le bozze delle illustrazioni senza `out`. Il fondo esce quasi bianco (#FDFDFD):
    portato al bianco della card, non se ne vede il riquadro."""
    presenter = brand.current().presenter
    if presenter is None:
        sys.exit(
            "le illustrazioni prendono lo stile dal foglio della presentatrice: "
            "il brand pack non ne ha una"
        )
    style = [presenter.folder / presenter.base_outfit / "foglio.webp"]
    out = drafts() / ILLUSTRATIONS if out is None else out
    image = generate(ILLUSTRATION_STYLE + subject, style, name, out)
    try:
        subprocess.run(
            ["magick", str(image), "-fuzz", "2%", "-fill", "white", "-opaque", "white", str(image)],
            check=True,
        )
    except FileNotFoundError, subprocess.CalledProcessError:
        sys.exit(f"{image}: generata, ma il fondo resta quasi bianco (manca ImageMagick 7?)")
    return image


def generate(prompt: str, references: Sequence[Path], name: str, out: Path) -> Path:
    """Un'immagine dal `prompt` con le immagini di riferimento, in `out/<name>.png`. Si ferma
    se Codex manca, se non è collegato a ChatGPT (una chiave API spenderebbe) o se non disegna."""
    if not NAME.fullmatch(name):
        sys.exit(f"«{name}»: il nome è in minuscolo, con cifre e trattini (forbici, eu-inc-1)")
    _check_login()
    # Senza le chiavi API nell'ambiente Codex può usare solo il login ChatGPT.
    environment = {key: value for key, value in os.environ.items() if key not in API_KEYS}
    with tempfile.TemporaryDirectory() as tmp:
        request = (
            "Use your built-in image generation tool to create ONE image. Do not write code and "
            f"do not call any API.\n\n{prompt}\n\nWhen the image is generated, copy it into the "
            f"current directory as {DRAWN}."
        )
        command = ["codex", "exec", "--skip-git-repo-check", "-s", "workspace-write", "-C", tmp]
        command += [request, *(arg for reference in references for arg in ("-i", str(reference)))]
        try:
            # Con stdin aperto `codex exec` aspetta altro input, e in background non parte mai.
            done = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=TIMEOUT,
                check=False,
                env=environment,
            )
        except subprocess.TimeoutExpired:
            sys.exit(f"Codex non ha finito in {TIMEOUT // 60} minuti: rilancia più tardi")
        drawn = Path(tmp) / DRAWN
        if not drawn.is_file():
            answer = "\n".join((done.stdout + done.stderr).strip().splitlines()[-5:])
            sys.exit(f"Codex non ha disegnato {name}:\n{answer}")
        out.mkdir(parents=True, exist_ok=True)
        target = out / f"{name}.png"
        shutil.move(drawn, target)
    return target


def _check_login() -> None:
    """Codex collegato all'account ChatGPT: con una chiave API ogni immagine si pagherebbe."""
    try:
        status = subprocess.run(
            ["codex", "login", "status"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except FileNotFoundError:
        sys.exit("Codex non è installato: npm install -g @openai/codex, poi codex login")
    except subprocess.TimeoutExpired:
        sys.exit("codex login status non risponde: controlla Codex e rilancia")
    if status.returncode != 0 or LOGGED_IN not in status.stdout + status.stderr:
        sys.exit("Codex non è collegato a un account ChatGPT: lancia codex login e scegli ChatGPT")
