"""The presenter's voice for a reel: the project's Speech Provider (`providers.speech` of
reelforge.toml) with the voice of the brand pack (the file of `[knowledge].speech_voice`,
speech_settings.py), checked with the project's Transcription Provider (`providers.transcription`).
Run it from the project, with a Python of at least 3.11
(`uv run --no-project --python '>=3.11' python voice.py …`).

voice.py lines <script.json> <folder>        one block per line of the script, with its pause
                                             after; every block is transcribed by the Transcription
                                             Provider and made again with another seed if it does
                                             not match; writes line-N.wav, voice.wav, voice.mp3
                                             and timings.json; run again, it skips the blocks
                                             with a line-N.wav
voice.py take <folder> "<text>" [seeds…]     variants of one sentence in <folder>/takes/, with
                                             what the Transcription Provider hears
voice.py pick <folder> <n> <take.mp3>        block n becomes that take; voice.wav and timings.json
                                             are assembled again
voice.py phrases <folder> [offset]           the spans of speech (silencedetect), to align the video
voice.py disclosure <caption.txt>            the caption says the voice is AI (ai_disclosure);
                                             without ai_disclosure, nothing to check
voice.py show                                the voice of the project, its Speech Provider and its
                                             Transcription Provider with their settings, without
                                             the keys
voice.py guide                               the Script Guide in use, its path and its content: how
                                             to write the script for the provider and its model

script.json: {"tags": [...], "pauses": [...]}. `tags` is the script with the intention of every
sentence ([excited], [short pause]…); it goes to the model as it is when the Script Guide says the
model performs the tags (`tags: performed`), without them otherwise. What the Transcription
Provider hears is compared with the text without tags. The file names are those of `[files]` in
the settings (speech_settings.NAMES)."""

import dataclasses
import difflib
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import speech_providers as providers
import speech_settings as settings
from speech_settings import Voice


def words(text: str, same: dict[str, str] | None = None) -> list[str]:
    """The words of a text, lowercase and without accents, with the spellings of `same` made one."""
    plain = unicodedata.normalize("NFD", text.lower())
    plain = "".join(c for c in plain if unicodedata.category(c) != "Mn")
    for variant, word in (same or {}).items():
        plain = plain.replace(variant.lower(), word.lower())
    return [w for w in re.split(r"[^a-z0-9-]+", plain) if w]


def score(voice: Voice, got: str, text: str) -> float:
    """How much of the said text the Transcription Provider heard, from 0 to 1."""
    same = voice.check.same
    said = words(providers.spoken(text), same)
    return difflib.SequenceMatcher(None, words(got, same), said).ratio()


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def speak(voice: Voice, text: str, out: Path, seed: int) -> None:
    out.write_bytes(providers.speech(voice, text, seed))


def heard(voice: Voice, path: Path) -> str | None:
    """What the Transcription Provider hears in a take, padded with half a second of silence at
    the edges, where it hears better. None if it does not answer or the check is skipped."""
    padded = path.with_name(path.stem + "-pad.wav")
    ffmpeg("-i", str(path), "-af", "adelay=500:all=1,apad=pad_dur=0.5", str(padded))
    try:
        return providers.transcribe(voice, padded)
    except providers.Unavailable as e:
        print(f"Transcription Provider unavailable ({e}): no check")
        return None
    finally:
        padded.unlink(missing_ok=True)


def seconds(p: Path) -> float:
    return float(
        subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0"]
            + [str(p)],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )


def trim(src: Path, dst: Path, pause: float) -> None:
    """Removes the silence at the edges and adds the pause after."""
    edge = "silenceremove=start_periods=1:start_threshold=-45dB"
    ffmpeg(
        "-i",
        str(src),
        "-af",
        f"{edge},areverse,{edge},areverse,apad=pad_dur={pause}",
        "-ar",
        "44100",
        "-ac",
        "1",
        str(dst),
    )


def assemble(voice: Voice, folder: Path, script: dict) -> None:
    """voice.wav, voice.mp3 and timings.json from the line-N.wav blocks (already cut, with their
    pause)."""
    names = voice.names
    times, at, parts = [], 0.0, []
    for n, (text, pause) in enumerate(zip(script["tags"], script["pauses"], strict=True), 1):
        # absolute path: the ffmpeg concat reads relative ones from the list
        part = (folder / f"{names['line']}-{n}.wav").resolve()
        talk = seconds(part) - pause
        said = providers.spoken(text)
        times.append({"n": n, "text": said, "start": round(at, 3), "end": round(at + talk, 3)})
        parts.append(part)
        at += talk + pause
    listing = folder / "lines.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in parts))
    wav, mp3 = folder / f"{names['voice']}.wav", folder / f"{names['voice']}.mp3"
    ffmpeg(
        "-f", "concat", "-safe", "0", "-i", str(listing),
        "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-ac", "1", str(wav),
    )  # fmt: skip
    ffmpeg("-i", str(wav), "-c:a", "libmp3lame", "-q:a", "2", str(mp3))
    listing.unlink()
    timed(times, providers.timed_words(voice, wav))
    (folder / names["timings"]).write_text(json.dumps(times, ensure_ascii=False, indent=1))
    print(f"{wav.name} {round(at, 2)} s, {names['timings']}")


def timed(times: list[dict], words: list[dict] | None) -> None:
    """The optional word timings of the blocks: each word the Transcription Provider timed in
    voice.wav goes to the block it starts in (`words`, [{"word", "start", "end"}], in seconds of
    voice.wav, for the pose changes of the presenter). Without them the blocks stay as they
    are."""
    if not words:
        return
    for block, after in zip(times, [*(t["start"] for t in times[1:]), None], strict=True):
        block["words"] = [
            word
            for word in words
            if (block is times[0] or word["start"] >= block["start"])
            and (after is None or word["start"] < after)
        ]


def lines(voice: Voice, script_path: str, folder: str) -> None:
    script, out = json.loads(Path(script_path).read_text()), Path(folder)
    names = voice.names
    takes = out / names["takes"]
    takes.mkdir(parents=True, exist_ok=True)
    for n, (text, pause) in enumerate(zip(script["tags"], script["pauses"], strict=True), 1):
        line = out / f"{names['line']}-{n}.wav"
        if line.exists():
            print(f"{n} already done: {line.name} (to redo it, remove it or use pick)")
            continue
        best, best_score = None, -1.0
        for seed in voice.seeds:
            raw = takes / f"{names['line']}-{n}-{seed}.mp3"
            speak(voice, text, raw, seed)
            got = heard(voice, raw)
            if got is None:
                # Without the Transcription Provider another seed cannot be judged: keep the
                # best one already checked, or this one if it is the first. Paid audio is never
                # lost.
                best = best or raw
                break
            ratio = score(voice, got, text)
            verdict = "OK" if ratio >= voice.pass_ratio else "NO"
            print(f"{n} seed {seed} {ratio:.2f} {verdict}: {got}")
            if ratio > best_score:
                best, best_score = raw, ratio
            if ratio >= voice.pass_ratio:
                break
        trim(best, line, pause)
    assemble(voice, out, script)


def take(voice: Voice, folder: str, text: str, *seeds: str) -> None:
    out = Path(folder) / voice.names["takes"]
    out.mkdir(parents=True, exist_ok=True)
    for seed in [int(s) for s in seeds] or [42, 5, 13]:
        raw = out / f"{voice.names['trial']}-{abs(hash(text)) % 10000}-{seed}.mp3"
        speak(voice, text, raw, seed)
        got = heard(voice, raw)
        print(seed, raw, "|", "not checked" if got is None else got)


def pick(voice: Voice, folder: str, n: str, audio: str) -> None:
    out = Path(folder)
    script = json.loads((out / voice.names["script"]).read_text())
    trim(Path(audio), out / f"{voice.names['line']}-{n}.wav", script["pauses"][int(n) - 1])
    assemble(voice, out, script)


def phrases(voice: Voice, folder: str, offset: str = "0") -> None:
    """The spans of speech of the assembled voice (pauses over 0.1 s at −35 dB), moved by offset."""
    o, wav = float(offset), Path(folder) / f"{voice.names['voice']}.wav"
    log = subprocess.run(
        ["ffmpeg", "-i", str(wav), "-af", "silencedetect=noise=-35dB:d=0.1", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    ).stderr
    cuts = [float(x) for x in re.findall(r"silence_(?:start|end): ([0-9.]+)", log)]
    edges = [0.0, *cuts, seconds(wav)]
    for a, b in zip(edges[::2], edges[1::2], strict=False):
        print(f"{a + o:6.2f} – {b + o:6.2f}")


def disclosure(voice: Voice, caption: str) -> None:
    """Exit 1 if the caption does not say that the voice is AI. Without an `ai_disclosure` in the
    settings there is nothing to check: it says so and exits 0."""
    if voice.ai_disclosure is None:
        print(f"{caption}: no ai_disclosure in the voice settings, no disclosure to check")
        return
    if voice.ai_disclosure not in Path(caption).read_text():
        raise SystemExit(f"{caption}: the caption must say «{voice.ai_disclosure}» (ai_disclosure)")
    print(f"{caption}: says the voice is AI")


def _shown(adapter: providers.Adapter) -> str:
    """The settings of an adapter on one line, with only the name of the variable of its key."""
    found = dataclasses.asdict(adapter)
    key = found.pop("key_env")
    return ", ".join(f"{k} = {v}" for k, v in found.items()) + (
        f", key ${key}" if key else ", no key"
    )


def show(voice: Voice) -> None:
    """The voice of the project: the settings, never the keys (only their variable names)."""
    print(f"voice: {voice.name}, language {voice.language}")
    print(f"provider: {voice.provider}, {_shown(voice.speech)}")
    print(f"settings: {voice.file}")
    if voice.synthetic is not None:
        print(f"synthetic: {str(voice.synthetic).lower()}")
    if voice.ai_disclosure is not None:
        print(f"captions say: {voice.ai_disclosure}")
    print(f"seeds {list(voice.seeds)}, pass at {voice.pass_ratio}")
    check = voice.check
    print(
        f"transcription: {check.provider}, {_shown(check.transcription)}"
        if check.transcription.url
        else f"transcription: {check.provider}, no url in [check.{check.provider}]: "
        "the check is skipped"
    )
    print("files: " + ", ".join(f"{k} = {v}" for k, v in voice.names.items()))


def guide(voice: Voice) -> None:
    """The Script Guide in use: the shipped one of the provider and its model, or the brand
    pack's own (`script_guide`)."""
    print(f"guide: {voice.guide.path}")
    print(voice.guide.path.read_text(), end="")


COMMANDS = {
    "lines": lines,
    "take": take,
    "pick": pick,
    "phrases": phrases,
    "disclosure": disclosure,
    "show": show,
    "guide": guide,
}


def main(argv: list[str]) -> None:
    cmd, *args = argv or ["-h"]
    if cmd not in COMMANDS:
        print(__doc__)
        return
    COMMANDS[cmd](settings.load(settings.info()), *args)


if __name__ == "__main__":
    main(sys.argv[1:])
