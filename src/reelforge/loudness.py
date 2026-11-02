"""Il volume di un reel dopo la resa: la misura EBU R128 di ffmpeg e la correzione verso il livello
dei social. HyperFrames mescola musica ed effetti senza portarli a un livello: i reel uscivano
intorno a -18 LUFS, più bassi degli altri nel feed."""

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# Il livello dei social: Instagram e TikTok stanno tra -16 e -14 LUFS integrati.
TARGET = -15.0
TOLERANCE = 1.0
# Il picco vero più alto ammesso, in dBTP: sopra, la codifica AAC dei social distorce.
PEAK_MAX = -1.0
# Il tetto del limitatore, in ampiezza (-3,1 dBFS): sotto PEAK_MAX anche dopo la ricodifica AAC,
# che alza i picchi di 1-2 dB (con 0,84 il reel di lancio usciva a +2 dBTP).
LIMIT = 0.70
# Sotto questa correzione, in dB, il file resta com'è: una ricodifica in meno.
MIN_GAIN = 0.3

INTEGRATED = re.compile(r"Integrated loudness:\s+I:\s+(-?[\d.]+|-inf) LUFS")
TRUE_PEAK = re.compile(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf) dBFS")


@dataclass
class Loudness:
    integrated: float  # LUFS
    peak: float  # dBTP


def parse(log: str) -> Loudness:
    """Il riepilogo che `ffmpeg -af ebur128=peak=true` scrive alla fine."""
    integrated, peak = INTEGRATED.search(log), TRUE_PEAK.search(log)
    if not integrated or not peak:
        raise ValueError("nessun riepilogo EBU R128: il file ha una traccia audio?")
    return Loudness(float(integrated[1]), float(peak[1]))


def measure(reel: Path) -> Loudness:
    done = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", reel, "-af", "ebur128=peak=true"]
        + ["-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    try:
        return parse(done.stderr)
    except ValueError as error:
        sys.exit(f"{reel}: {error}")


def gain(measured: Loudness) -> float:
    """Quanti dB mancano al livello dei social; 0 se il reel ci è già vicino."""
    missing = TARGET - measured.integrated
    return 0.0 if abs(missing) < MIN_GAIN else round(missing, 1)


def normalize(reel: Path) -> Loudness:
    """Porta il reel al livello dei social, col limitatore sui picchi; il video si copia senza
    ricodificarlo. Restituisce la misura dopo la correzione."""
    measured = measure(reel)
    db = gain(measured)
    if not db:
        return measured
    louder = reel.with_name(f"{reel.stem}.livello{reel.suffix}")
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", reel, "-c:v", "copy"]
        + ["-af", f"volume={db}dB,alimiter=limit={LIMIT}:level=false:attack=1:release=60"]
        + ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", louder],
        check=True,
    )
    louder.replace(reel)
    return measure(reel)


def problems(measured: Loudness) -> list[str]:
    found = []
    if abs(measured.integrated - TARGET) > TOLERANCE:
        found.append(f"audio a {measured.integrated} LUFS, fuori da {TARGET} ± {TOLERANCE}")
    if measured.peak > PEAK_MAX:
        found.append(f"picco a {measured.peak} dBTP, al più {PEAK_MAX}")
    return found


def report(measured: Loudness) -> str:
    return f"audio: {measured.integrated} LUFS, picco {measured.peak} dBTP"
