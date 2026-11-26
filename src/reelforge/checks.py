"""Project-declared check commands (`[checks]` in reelforge.toml): run by `reelforge check`
after the engine rules pass, from the project root and without a shell, with the post identifier
appended."""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

# Seconds before a single check command counts as stuck, within the hook's 60-second limit.
TIMEOUT = 30
# Dedicated exit code when no rule or check failed, but one or more checks could not run.
UNAVAILABLE = 3


@dataclass(frozen=True)
class Report:
    """Outcome of running project-declared checks: rule failures vs checks that could not run."""

    failures: tuple[str, ...] = ()
    unavailable: tuple[str, ...] = ()


def run(
    commands: Sequence[Sequence[str]],
    post_id: str,
    root: Path,
    *,
    timeout: float | None = None,
) -> Report:
    """Runs every declared command in order from `root` with `post_id` appended, separating
    non-zero exits (rule failures) from commands that could not start or finish."""
    seconds = TIMEOUT if timeout is None else timeout
    failures: list[str] = []
    unavailable: list[str] = []
    for command in commands:
        shown = " ".join((*command, post_id))
        try:
            done = subprocess.run(
                [*command, post_id],
                cwd=root,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=seconds,
            )
        except OSError as error:
            unavailable.append(f"check could not start ({shown}): {error}")
            continue
        except subprocess.TimeoutExpired:
            unavailable.append(f"check did not finish in {seconds} s ({shown})")
            continue
        if done.returncode != 0:
            output = [part.strip() for part in (done.stderr, done.stdout) if part.strip()]
            said = "\n".join(output) if output else f"exit {done.returncode}, without a message"
            failures.append(f"{shown}:\n{said}")
    return Report(tuple(failures), tuple(unavailable))
