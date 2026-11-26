"""Project-declared check commands (`[checks]` in reelforge.toml): run by `reelforge check`
after the engine rules pass, from the project root and without a shell, with the post identifier
appended."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

# Seconds before a single check command counts as stuck, within the hook's 60-second limit.
TIMEOUT = 30


def run(
    commands: Sequence[Sequence[str]],
    post_id: str,
    root: Path,
    *,
    timeout: float = TIMEOUT,
) -> list[str]:
    """Runs every declared command in order from `root` with `post_id` appended and returns a
    failure message for each non-zero exit."""
    failures: list[str] = []
    for command in commands:
        shown = " ".join((*command, post_id))
        done = subprocess.run(
            [*command, post_id],
            cwd=root,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
        )
        if done.returncode != 0:
            output = [part.strip() for part in (done.stderr, done.stdout) if part.strip()]
            said = "\n".join(output) if output else f"exit {done.returncode}, without a message"
            failures.append(f"{shown}:\n{said}")
    return failures
