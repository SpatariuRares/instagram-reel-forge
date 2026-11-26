"""The check hook of the Claude Code plugin (#413): after a Write or Edit of a post's copy.json or
facts.json, `reelforge check` on that post, so whoever wrote the text (an agent included) reads the
broken rules right away.

`reelforge hook-check` reads the PostToolUse payload of Claude Code on stdin (`tool_input.file_path`
and `cwd`). It looks for reelforge.toml walking up from the edited file and, when the file is not
under a project (content in a separate repo, reached through a symlink), walking up from the
session's folder. It checks only a post folder inside the declared content or examples folders:
`<folder>/<post>/` or `<folder>/<state>/<post>/`, with the state names of the configuration. The
exit code is the hook's: 0 and silent when there is nothing to check or the rules hold, 2 with the
reasons on stderr when rules or declared project checks fail, and 0 with a warning on stderr when
declared project checks could not run.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TextIO

from . import checks
from .config import Config, ConfigError, find, load

# The files of a post that `check` reads.
FILES = ("copy.json", "facts.json")
# Seconds before a check counts as stuck: the hook must not hold the session.
TIMEOUT = 60
# The lines of `check` output returned to the writer.
LINES = 20
# Exit codes of a Claude Code hook: 2 shows stderr to the model.
SILENT, BLOCKING = 0, 2


def project_of(file: Path, cwd: Path | None) -> Config | None:
    """The configuration of the project of `file` or, if none, of the session folder `cwd`; None
    if neither is in a project. A reelforge.toml that exists but is broken raises ConfigError."""
    for start in (file.parent, cwd):
        if start is None:
            continue
        try:
            find(start.resolve())
        except ConfigError:
            continue
        return load(start)
    return None


def post_of(file: Path, config: Config) -> tuple[str, bool] | None:
    """The post of `file` and whether it is an example (`--example`), if `file` is a copy.json or
    facts.json in a post folder of the declared content or examples; else None."""
    if file.name not in FILES:
        return None
    folder = file.resolve().parent
    for base, example in ((config.examples, True), (config.content, False)):
        try:
            parts = folder.relative_to(base.resolve()).parts
        except ValueError:
            continue
        if len(parts) == 1 and parts[0] not in config.states:
            return parts[0], example
        if len(parts) == 2 and parts[0] in config.states:
            return parts[1], example
    return None


def _output_lines(done: subprocess.CompletedProcess[str]) -> list[str]:
    """The last LINES lines of stderr and stdout from `done`."""
    parts = [part.strip() for part in (done.stderr, done.stdout) if part.strip()]
    return "\n".join(parts).splitlines()[-LINES:]


def run(payload: str, stderr: TextIO) -> int:
    """The hook on the PostToolUse `payload`: the exit code, with the reasons on `stderr`."""
    try:
        data = json.loads(payload)
    except ValueError:
        return SILENT
    tool_input = data.get("tool_input") if isinstance(data, dict) else None
    path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(path, str) or not path:
        return SILENT
    session = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR")
    cwd = Path(session) if isinstance(session, str) and session else None
    file = Path(path) if Path(path).is_absolute() or cwd is None else cwd / path
    # Facts come first, then the texts: without copy.json there is nothing to check yet.
    if file.name not in FILES or not (file.parent / "copy.json").is_file():
        return SILENT
    try:
        config = project_of(file, cwd)
    except ConfigError as error:
        print(f"instagram-reel-forge: {error}", file=stderr)
        return BLOCKING
    found = post_of(file, config) if config is not None else None
    if found is None:
        return SILENT
    post, example = found
    # -P: the project root, where the check runs, is not on the module path, as for the command.
    command = [sys.executable, "-P", "-m", "reelforge", "check", post]
    if example:
        command.append("--example")
    shown = " ".join(command[3:])
    try:
        done = subprocess.run(
            command, cwd=config.root, capture_output=True, text=True, timeout=TIMEOUT
        )
    except subprocess.TimeoutExpired:
        print(f"{post}: `{shown}` did not finish in {TIMEOUT} seconds", file=stderr)
        return BLOCKING
    if done.returncode == 0:
        return SILENT
    unavailable = done.returncode == checks.UNAVAILABLE
    header = (
        f"{post}: extra checks did not run (`{shown}`):"
        if unavailable
        else f"{post}: {file} breaks the content rules (`{shown}`):"
    )
    print(header, file=stderr)
    if output := _output_lines(done):
        print("\n".join(output), file=stderr)
    return SILENT if unavailable else BLOCKING


def main() -> None:
    """`reelforge hook-check`: the hook on the payload on stdin."""
    sys.exit(run(sys.stdin.read(), sys.stderr))
