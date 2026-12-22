"""words.json for a montage reel: the spoken words of voices/voice.wav with their times.

    uv run --no-project --python '>=3.11' python <skill>/scripts/words.py <post folder>
        [--language it] [--model <ggml model>] [--force]

It runs whisper-cli (whisper.cpp) with one word per segment on <post>/voices/voice.wav (written by
`reelforge montage assemble`) and writes <post>/words.json as [{"word", "start", "end"}] in seconds
of the cut timeline. The model is --model, else $WHISPER_MODEL, else
~/.local/share/whisper-models/ggml-large-v3-turbo.bin. An existing words.json is kept (it may hold
the author's corrections) unless --force. The Engine never transcribes: this script is the skill's.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_MODEL = Path.home() / ".local/share/whisper-models/ggml-large-v3-turbo.bin"


def from_whisper(data: dict) -> list[dict]:
    """The words of a whisper-cli `-ojf` transcription (one word per segment), in seconds,
    without empty segments, with start never before the previous word's end."""
    words: list[dict] = []
    for segment in data.get("transcription", []):
        text = segment.get("text", "").strip()
        if not text:
            continue
        start = segment["offsets"]["from"] / 1000
        end = segment["offsets"]["to"] / 1000
        if words and start < words[-1]["end"]:
            start = words[-1]["end"]
        words.append({"word": text, "start": round(start, 3), "end": round(max(end, start), 3)})
    return words


def transcribed(wav: Path, language: str, model: Path) -> dict:
    with tempfile.TemporaryDirectory() as scratch:
        mono = Path(scratch) / "voice16k.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(wav),
                "-ar",
                "16000",
                "-ac",
                "1",
                str(mono),
            ],
            check=True,
        )
        out = Path(scratch) / "words"
        subprocess.run(
            [
                "whisper-cli",
                "-m",
                str(model),
                "-f",
                str(mono),
                "-l",
                language,
                "-ml",
                "1",
                "-sow",
                "-ojf",
                "-of",
                str(out),
                "-np",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        return json.loads(out.with_suffix(".json").read_text())


def main(argv: list[str]) -> None:
    if not argv or argv[0] in {"-h", "--help"}:
        print(__doc__)
        return
    post = Path(argv[0])
    language = argv[argv.index("--language") + 1] if "--language" in argv else "it"
    model = Path(
        argv[argv.index("--model") + 1]
        if "--model" in argv
        else os.environ.get("WHISPER_MODEL", DEFAULT_MODEL)
    )
    wav = post / "voices" / "voice.wav"
    target = post / "words.json"
    if not wav.exists():
        sys.exit(f"{wav} is missing: run `reelforge montage assemble <post>` first")
    if target.exists() and "--force" not in argv:
        sys.exit(f"{target} exists (it may hold corrections): pass --force to transcribe again")
    for tool in ("ffmpeg", "whisper-cli"):
        if shutil.which(tool) is None:
            sys.exit(f"{tool} is not on PATH")
    if not model.exists():
        sys.exit(f"whisper model {model} is missing: pass --model or set WHISPER_MODEL")
    words = from_whisper(transcribed(wav, language, model))
    target.write_text(json.dumps(words, ensure_ascii=False, indent=1) + "\n")
    print(f"{target}: {len(words)} words, {words[-1]['end'] if words else 0:.2f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
