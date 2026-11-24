"""The images of the page (the presenter sheets, the illustrations of the explainers, the memes)
generated with Codex, logged in with the user's ChatGPT account: no paid API. The only module that
runs `codex`."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from . import brand

# The kinds of image, by their command-line name, and the drafts folder of each one inside the
# brand pack. The folder names are those of the first release, kept so existing brand packs work;
# the old command-line names (the folder names) still work as aliases.
SHEETS, MEMES, ILLUSTRATIONS = "fogli", "meme", "illustrazioni"
FOLDERS = {"sheets": SHEETS, "memes": MEMES, "illustrations": ILLUSTRATIONS}
KINDS = (*FOLDERS, *FOLDERS.values())
# The drafts folder of the images, in the presenter folder or in the brand pack.
DRAFTS = "bozze"
# The character sheet of an outfit, whose drawing style the illustrations copy.
SHEET = "foglio.webp"
# An image takes about a minute and a half: past ten, Codex is stuck.
TIMEOUT = 600
# The file Codex copies into its working folder, one per image.
DRAWN = "image.png"
# The file name in the folder of its kind, checked before spending the quota.
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
# The keys `codex exec` would use instead of the ChatGPT login, paying for each image.
API_KEYS = ("OPENAI_API_KEY", "CODEX_API_KEY")
LOGGED_IN = "Logged in using ChatGPT"
# The style of the illustrations: the line of the presenter (her sheet is attached only for
# that), no people, no lettering or brands, and the white background of the card that holds
# them. A drawing is an asset of the library, not of a single post: it shows the idea, and the
# card carries the text of the post.
ILLUSTRATION_STYLE = (
    "The attached image is ONLY a reference for the drawing style: modern flat 2D illustration, "
    "bold clean black outlines, simple cel shading with at most one shadow tone, crisp vector "
    "look. Do NOT draw the character from the reference, and draw no people at all. No text, no "
    "letters, no numbers, no logos, no brand marks. Square image, one centered illustration with "
    "generous empty margin around it, on a plain pure white background. Do not use lime or "
    "yellow-green. It is a reusable stock asset: draw the general idea, with no detail tied to "
    "one specific date, event or post.\n\nSUBJECT: "
)


def folder_of(kind: str) -> str:
    """The drafts folder of a kind of image, by its English or its older name."""
    return FOLDERS.get(kind, kind)


def drafts() -> Path:
    """Where the images go: only drafts, one folder per kind, never directly among the assets,
    the poses or the content, where they are copied only after approval. The other folders of the
    drafts (references, prompts) are filled by whoever works by hand. It is in the presenter
    folder of the brand pack or, without, in the brand pack; read when needed, not on import."""
    pack = brand.current()
    return (pack.presenter.folder if pack.presenter else pack.folder) / DRAFTS


def illustration(name: str, subject: str, out: Path | None = None) -> Path:
    """The illustration of a slide of the explainer, in the style of the presenter (her sheet),
    among the illustration drafts without `out`. The background comes out almost white
    (#FDFDFD): brought to the white of the card, its frame does not show."""
    presenter = brand.current().presenter
    if presenter is None:
        sys.exit(
            "the illustrations take their style from the presenter sheet: "
            "the brand pack has no presenter"
        )
    style = [presenter.folder / presenter.base_outfit / SHEET]
    out = drafts() / ILLUSTRATIONS if out is None else out
    image = generate(ILLUSTRATION_STYLE + subject, style, name, out)
    try:
        subprocess.run(
            ["magick", str(image), "-fuzz", "2%", "-fill", "white", "-opaque", "white", str(image)],
            check=True,
        )
    except FileNotFoundError, subprocess.CalledProcessError:
        sys.exit(f"{image}: generated, but the background stays almost white (ImageMagick 7?)")
    return image


def generate(prompt: str, references: Sequence[Path], name: str, out: Path) -> Path:
    """An image from the `prompt` with the reference images, in `out/<name>.png`. Stops if Codex
    is missing, if it is not logged in to ChatGPT (an API key would spend) or if it draws
    nothing."""
    if not NAME.fullmatch(name):
        sys.exit(f"«{name}»: the name is lowercase, with digits and dashes (scissors, eu-inc-1)")
    _check_login()
    # Without the API keys in the environment Codex can only use the ChatGPT login.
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
            # With stdin open `codex exec` waits for more input, and in the background never
            # starts.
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
            sys.exit(f"Codex did not finish in {TIMEOUT // 60} minutes: run it again later")
        drawn = Path(tmp) / DRAWN
        if not drawn.is_file():
            answer = "\n".join((done.stdout + done.stderr).strip().splitlines()[-5:])
            sys.exit(f"Codex did not draw {name}:\n{answer}")
        out.mkdir(parents=True, exist_ok=True)
        target = out / f"{name}.png"
        shutil.move(drawn, target)
    return target


def _check_login() -> None:
    """Codex logged in to the ChatGPT account: with an API key each image would be paid for."""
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
        sys.exit("Codex is not installed: npm install -g @openai/codex, then codex login")
    except subprocess.TimeoutExpired:
        sys.exit("codex login status does not answer: check Codex and run it again")
    if status.returncode != 0 or LOGGED_IN not in status.stdout + status.stderr:
        sys.exit("Codex is not logged in to a ChatGPT account: run codex login and pick ChatGPT")
