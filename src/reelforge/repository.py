"""Il repo dei contenuti (content/, il clone di auxio-social-contenuti): commit e push dei file
cambiati dallo studio, sul `main` di quel repo, con commit diretti come il resto
(social/README.md)."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

# Il comando del controllo di versione; i test lo sostituiscono con uno finto, mai quello vero.
GIT = ("git",)
BRANCH = "main"


def tracked(repo: Path, path: str, git: Sequence[str] = GIT) -> bool:
    """Se git conosce almeno un file sotto `path` (relativo a `repo`)."""
    try:
        done = subprocess.run(
            [*git, "-C", str(repo), "ls-files", "--error-unmatch", "--", path],
            capture_output=True,
            check=False,
        )
    except OSError:
        return False
    return done.returncode == 0


def commit_and_push(
    repo: Path, paths: Sequence[str], message: str, git: Sequence[str] = GIT
) -> str | None:
    """Committa solo i file `paths` (relativi a `repo`) col messaggio `message` e pusha su `main`:
    il resto di content/ (una bozza a metà) resta com'è. None se è andato tutto, se no il perché,
    col passo che si è fermato: i file restano scritti, e si salvano a mano."""
    for step in (
        ["add", "--", *paths],
        ["commit", "-m", message, "--", *paths],
        ["push", "origin", f"HEAD:{BRANCH}"],
    ):
        try:
            done = subprocess.run(
                [*git, "-C", str(repo), *step], capture_output=True, text=True, check=False
            )
        except OSError as error:
            return f"{step[0]}: {error}"
        if done.returncode:
            return f"{step[0]}: {(done.stderr or done.stdout).strip()}"
    return None
