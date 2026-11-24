"""The content repo (content/, usually a separate clone): commit and push of the files changed by
the engine or the project's tools, on the `main` of that repo, with direct commits."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

# The version control command; the tests replace it with a fake one, never the real one.
GIT = ("git",)
BRANCH = "main"


def tracked(repo: Path, path: str, git: Sequence[str] = GIT) -> bool:
    """Whether git knows at least one file under `path` (relative to `repo`)."""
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
    """Commits only the files `paths` (relative to `repo`) with the message `message` and pushes
    to `main`: the rest of content/ (a half-done draft) stays as it is. None if everything went
    well, otherwise why, with the step that stopped: the files stay written, and are saved by
    hand."""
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
