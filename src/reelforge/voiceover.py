"""The Voiceover of a post, as the `voice` skill writes it in the voices folder of the post:
voice.wav, the whole spoken audio, and timings.json, where each block of the script starts and
ends. One script block is one scene of the reel: the voiceover sets how long the scenes last and
becomes a track of the reel (compose.reel). A post without the two files has no voiceover and its
reel stays as it was."""

import json
import sys
import tomllib
import wave
from dataclasses import dataclass
from pathlib import Path

from . import brand
from .paths import post_folder

# The voices folder of a post, and the names of the two files: those of the `voice` skill
# (skills/voice/scripts/speech_settings.py), which `[files]` of the speech_voice settings of the
# brand pack ([knowledge]) may change. `voice` is without the extension: voice.wav.
FOLDER = "voices"
KEY = "speech_voice"
NAMES = {"voice": "voice", "timings": "timings.json"}
# Where the reel project keeps its copy of voice.wav.
ASSET = "assets/voice.wav"


@dataclass(frozen=True)
class Voiceover:
    """voice.wav, how long it lasts and where each block of the script starts, in seconds."""

    wav: Path
    seconds: float
    starts: tuple[float, ...]


def names() -> dict[str, str]:
    """The names of the two files: those `[files]` of the speech_voice settings of the brand pack
    declares, the skill's for the others and without the settings."""
    settings = brand.current().knowledge.get(KEY)
    if settings is None or not settings.is_file():
        return dict(NAMES)
    try:
        files = tomllib.loads(settings.read_text()).get("files", {})
    except tomllib.TOMLDecodeError as error:
        sys.exit(f"{settings}: not TOML ({error})")
    return {name: files.get(name, default) for name, default in NAMES.items()}


def found(cf: str, content: Path, scenes: int) -> Voiceover | None:
    """The voiceover of the post `cf`, in the voices folder of its post folder, for a reel of
    `scenes` scenes; None without one. Stops if only one of the two files is there or if the
    script has more blocks than the reel scenes."""
    folder = post_folder(cf, content) / FOLDER
    named = names()
    wav, timings = folder / f"{named['voice']}.wav", folder / named["timings"]
    if not wav.is_file() and not timings.is_file():
        return None
    for present, missing in ((wav, timings), (timings, wav)):
        if not missing.is_file():
            sys.exit(f"{cf}: {present} without {missing.name}, the voiceover needs both")
    with wave.open(str(wav)) as audio:
        seconds = audio.getnframes() / audio.getframerate()
    starts = tuple(float(block["start"]) for block in json.loads(timings.read_text()))
    if len(starts) > scenes:
        sys.exit(
            f"{cf}: the voiceover has {len(starts)} blocks and the reel {scenes} scenes:"
            " one script block per scene"
        )
    return Voiceover(wav, seconds, starts)
