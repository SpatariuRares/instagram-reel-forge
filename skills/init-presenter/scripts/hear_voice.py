"""Hear a draft voice before it is saved: the `show` and `take` commands of the `voice` skill's
voice.py, with the voice file given here instead of the one `[knowledge].speech_voice` declares.

The `init-presenter` skill writes the voice file, plays a test line made with it, and declares it
in `[knowledge]` only when the owner keeps the voice: a session stopped before that leaves the
voice step missing, never done unheard. The rest of the project (Speech Provider, page language,
keys, Transcription Provider) is read as voice.py reads it, from `reelforge info --json`.

Usage, from the project root, with a Python of at least 3.11
(`uv run --no-project --python '>=3.11' python hear_voice.py …`):

    hear_voice.py <voice file> show                       the draft voice and its settings
    hear_voice.py <voice file> take <folder> "<text>" [seeds…]
                                                          takes of the text in <folder>/takes/

Standard library only, as the `voice` skill's scripts it imports.
"""

import sys
from pathlib import Path

# The scripts of the `voice` skill, next to this skill: one way to make a take.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "voice" / "scripts"))

import speech_settings as settings  # noqa: E402
import voice  # noqa: E402

COMMANDS = ("show", "take")
USAGE = 'usage: hear_voice.py <voice file> show | take <folder> "<text>" [seeds…]'


def project(file: Path) -> dict:
    """The `reelforge info --json` of the project, with `file` as its voice."""
    info = settings.info()
    entry = {"path": str(file.resolve()), "exists": file.is_file()}
    return {**info, "knowledge": {**(info.get("knowledge") or {}), settings.KEY: entry}}


def main(argv: list[str]) -> None:
    if len(argv) < 2 or argv[1] not in COMMANDS:
        raise SystemExit(USAGE)
    file, command, *args = argv
    voice.COMMANDS[command](settings.load(project(Path(file))), *args)


if __name__ == "__main__":
    main(sys.argv[1:])
