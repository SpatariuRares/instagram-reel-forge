"""The presenter track step: after the final audio, voice.wav analysed once into the presenter
track, which `render` reads (voiceover.found) to lip sync the talking poses. Like outfit.py it
needs numpy (the `outfit` extra), which the rest of the engine does not use: render only reads
the track. `reelforge presenter-track <name>` writes, in the voices folder of the post, next to
voice.wav:

    presenter-track.json
    {"version": 1,
     "mouth": {"rate": 15, "lead": 0.03, "visemes": ["rest", "rest", "closed", "open", …]},
     "bob": {"rate": 15, "envelope": [0, 0, 0.42, 0.61, …]},
     "poses": [[3.5, "point"], …]}

One viseme per frame of the mouth (`rate` per second, frame i shown from i/rate - lead): `rest`
(the pose's own mouth) in silence, `closed` on short dips, `fv` on fricatives, `small` when
quiet, `round` / `open` / `wide` when louder, by the brightness of the voice (spectral centroid),
so it works in any language. The bob envelope, one level from 0 to 1 per frame at i/rate, is the
talking bob of the presenter. `poses` are the pose changes inside the scenes (pose_track.py);
the blinks (blinks.py) go under `blink`, away from the scene starts and pose changes. Same
voice.wav, timings and post, same track, byte for byte. Each later feature of the
track (blinks, pose changes) gets its own top-level key; `version` changes only for a format
render can no longer read. If the audio is redone, the step is run again: render stops on a track
older than voice.wav or timings.json.

Derived from build-presenter.py of Talking Explainer
(https://github.com/brewed-ops/talking-explainer), MIT License, Copyright (c) 2026 Kenneth Villar
(docs/licenses/talking-explainer.txt): the voice envelope with its gate and its fast attack and
slow release, and the visemes from the loudness and the spectral centroid of each frame, with
their thresholds and the de-flicker. Reads the WAV with the standard library in place of ffmpeg.
"""

import json
import sys
import wave
from pathlib import Path

from . import blinks, pose_track
from .paths import post_folder
from .voiceover import FOLDER, TRACK, TRACK_VERSION, file_names, starts_of

# The rate of the analysis, as Talking Explainer: the voice at 16 kHz, 15 frames per second, the
# mouth shown 30 ms before its sound, a window of 1024 samples for the spectrum.
SAMPLE_RATE = 16000
RATE = 15
LEAD = 0.03
WINDOW = 1024
# The bob: the level under this fraction of the loud voice is silence; how fast it follows a
# rise and a fall.
GATE = 0.12
ATTACK, RELEASE = 0.6, 0.25
# The visemes: a frame above this fraction of the loud voice is voiced; a silence this many
# frames long rests the mouth, a shorter one closes it; above this frequency a sound is hissed.
VOICED = 0.1
REST_FRAMES = 4
HISS = 3500
FV_LEVEL, SMALL_LEVEL = 0.55, 0.3


def presenter_track(cf: str, content: Path) -> Path:
    """The presenter track of the post `cf` from its voice.wav, written next to it; stops without
    voice.wav."""
    folder = post_folder(cf, content) / FOLDER
    wav = folder / file_names().wav
    if not wav.is_file():
        sys.exit(f"{cf}: no {wav}, the presenter track needs the Voiceover (the `voice` skill)")
    x = samples(wav)
    track = analysed(x)
    track["poses"] = pose_track.poses(cf, content)
    track[blinks.KEY] = blinked(cf, folder, len(x) / SAMPLE_RATE, track["poses"])
    target = folder / TRACK
    target.write_text(json.dumps(track, separators=(",", ":")) + "\n")
    return target


def blinked(cf: str, folder: Path, seconds: float, poses: list) -> dict:
    """The blinks of the track (blinks.py), seeded by the post, away from the scene starts of
    timings.json and from the pose changes `poses` ([time, pose])."""
    timings = folder / file_names().timings
    starts = starts_of(timings, seconds) if timings.is_file() else ()
    changes = tuple(at for at, _ in poses)
    return blinks.track(cf, seconds, tuple(sorted({*starts, *changes})))


def samples(wav: Path):
    """voice.wav as mono samples from -1 to 1 at 16 kHz; stops if it is not a 16-bit PCM WAV."""
    import numpy as np

    try:
        with wave.open(str(wav)) as audio:
            width, channels, rate = audio.getsampwidth(), audio.getnchannels(), audio.getframerate()
            frames = audio.readframes(audio.getnframes())
    except (wave.Error, EOFError) as error:
        sys.exit(f"{wav}: not a WAV ({error})")
    if width != 2:
        sys.exit(f"{wav}: {8 * width}-bit samples, the presenter track reads 16-bit PCM")
    x = np.frombuffer(frames, "<i2").astype(np.float64) / 32768
    x = x.reshape(-1, channels).mean(axis=1)
    if rate != SAMPLE_RATE:
        times = np.arange(round(len(x) * SAMPLE_RATE / rate)) / SAMPLE_RATE
        x = np.interp(times, np.arange(len(x)) / rate, x)
    return x


def analysed(x) -> dict:
    """The track of the samples `x`: the visemes of the mouth and the bob envelope."""
    return {
        "version": TRACK_VERSION,
        "mouth": {"rate": RATE, "lead": LEAD, "visemes": visemes(x)},
        "bob": {"rate": RATE, "envelope": envelope(x)},
    }


def envelope(x) -> list[float]:
    """The bob: the loudness of each frame over the loud voice, gated, with a fast attack and a
    slower release, to 3 decimals."""
    import numpy as np

    hop = SAMPLE_RATE // RATE
    n = len(x) // hop
    if not n:
        return []
    rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(1))
    level = np.clip(rms / (np.percentile(rms, 95) + 1e-9), 0, 1)
    level[level < GATE] = 0
    smooth = np.zeros_like(level)
    for i in range(1, n):
        k = ATTACK if level[i] > smooth[i - 1] else RELEASE
        smooth[i] = smooth[i - 1] + k * (level[i] - smooth[i - 1])
    return [round(float(value), 3) + 0 for value in smooth]


def visemes(x) -> list[str]:
    """One viseme per frame, from its loudness, its spectral centroid and its share of hiss."""
    import numpy as np

    hop = SAMPLE_RATE // RATE
    n = len(x) // hop
    if not n:
        return []
    window = np.hanning(WINDOW)
    freqs = np.fft.rfftfreq(WINDOW, 1 / SAMPLE_RATE)
    rms, centroid, hiss = np.zeros(n), np.zeros(n), np.zeros(n)
    for i in range(n):
        middle = i * hop + hop // 2
        segment = x[max(0, middle - WINDOW // 2) : middle + WINDOW // 2]
        segment = np.pad(segment, (0, WINDOW - len(segment)))
        power = np.abs(np.fft.rfft(segment * window)) ** 2
        total = power.sum() + 1e-12
        rms[i] = np.sqrt((x[i * hop : (i + 1) * hop] ** 2).mean())
        centroid[i] = (power * freqs).sum() / total
        hiss[i] = power[freqs > HISS].sum() / total
    level = np.clip(rms / (np.percentile(rms, 95) + 1e-9), 0, 1)
    voiced = level > VOICED
    if not voiced.any():
        return ["rest"] * n
    c30, c70 = np.percentile(centroid[voiced], [30, 70])
    h80 = np.percentile(hiss[voiced], 80)
    shapes = []
    for i in range(n):
        if not voiced[i]:
            end = i
            while end < n and not voiced[end]:
                end += 1
            begin = i
            while begin > 0 and not voiced[begin - 1]:
                begin -= 1
            shapes.append("rest" if end - begin >= REST_FRAMES else "closed")
        elif hiss[i] > h80 and level[i] < FV_LEVEL:
            shapes.append("fv")
        elif level[i] < SMALL_LEVEL:
            shapes.append("small")
        elif centroid[i] < c30:
            shapes.append("round")
        elif centroid[i] > c70:
            shapes.append("wide")
        else:
            shapes.append("open")
    # A one-frame island reads as flicker (closures excepted).
    for i in range(1, n - 1):
        if shapes[i - 1] == shapes[i + 1] != shapes[i] and shapes[i] != "closed":
            shapes[i] = shapes[i - 1]
    return shapes
