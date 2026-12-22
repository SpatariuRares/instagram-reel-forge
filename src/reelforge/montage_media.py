"""The footage of a montage reel: the author's clips cut by an edit decision list.
`<post>/cuts.json` lists the cuts in order, each a stretch of a clip of the footage folder
(`footage` of copy.json, relative to the project root and outside the post folder, so the
delivery fingerprint never hashes gigabytes), with an optional punch-in:

    [{"clip": "take4.mov", "in": 0.0, "out": 5.8},
     {"clip": "take4.mov", "in": 5.9, "out": 16.62, "zoom": 1.12, "focus": [0.45, 0.47]}]

`assemble` burns the cuts into `<renders>/<id>/montage/footage.mp4` (1080×1920, 30 fps, H.264,
AAC) and writes the cut audio, cleaned, as `<post>/voices/voice.wav`; it encodes again only when
cuts.json, a clip (size and mtime) or the engine version change. `silences` finds the speech
ranges of a clip, the raw material of a cuts.json. Every ffprobe and ffmpeg call goes through
`media_probe.run`."""

import functools
import hashlib
import importlib.metadata
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import media_probe

CUTS = "cuts.json"
# The voice of the post, where the Voiceover reads it (voiceover.FOLDER, FileNames.wav).
VOICES, VOICE = "voices", "voice.wav"
WIDTH, HEIGHT, FPS = 1080, 1920, 30
RATE = 48000
# The audio fade at each end of a cut, so no cut clicks; a quarter of a very short cut.
FADE = 0.012
# The cleaning of the cut audio: rumble off, light denoise, gentle compression.
CLEAN = (
    "highpass=f=80,afftdn=nr=8:nf=-50,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120"
)
# The transfers of HDR video: HLG and PQ, tone-mapped to SDR bt709.
HDR = ("arib-std-b67", "smpte2084")
# The clips of a footage folder, by extension.
MEDIA = {".mov", ".mp4", ".m4v", ".mkv", ".webm", ".avi", ".wav", ".m4a", ".mp3", ".aac", ".flac"}
# How far past the end of its clip a cut may end, for the rounding of the durations.
SLACK = 0.05


class MontageError(Exception):
    """cuts.json is missing or malformed, or the cuts do not fit their clips: the message says
    which cut and why."""


@dataclass(frozen=True)
class Cut:
    """One cut: from `start` to `end` seconds of `clip`, cropped around `focus` (x, y from 0 to
    1 of the frame) by `zoom` (1 the whole frame)."""

    clip: str
    start: float
    end: float
    zoom: float = 1.0
    focus: tuple[float, float] = (0.5, 0.5)

    @property
    def seconds(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class Assembly:
    """The assembled footage, its voice and how long they last, in seconds of the cut
    timeline."""

    footage: Path
    voice: Path
    seconds: float


def engine_version() -> str:
    try:
        return importlib.metadata.version("instagram-reel-forge")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def load_cuts(post_folder: Path) -> list[Cut]:
    """The cuts of `<post_folder>/cuts.json`, in order, with zoom 1.0 and focus [0.5, 0.5] when
    they are not given. Raises MontageError when the file is missing, not JSON, or a cut lacks a
    field or has one of the wrong type."""
    path = post_folder / CUTS
    if not path.is_file():
        raise MontageError(f"{path} is missing: list the cuts of the footage there")
    try:
        found = json.loads(path.read_text())
    except ValueError as error:
        raise MontageError(f"{path}: not JSON ({error})") from None
    if not isinstance(found, list) or not found:
        raise MontageError(f'{path}: a list of cuts, [{{"clip": …, "in": …, "out": …}}, …]')
    cuts = []
    for n, item in enumerate(found, start=1):
        where = f"{path}: cut {n}"
        if not isinstance(item, dict):
            raise MontageError(f"{where}: an object with `clip`, `in` and `out`")
        if not isinstance(item.get("clip"), str) or not item["clip"]:
            raise MontageError(f"{where}: `clip` is the file name of a clip of the footage")
        for key in ("in", "out"):
            if not _number(item.get(key)):
                raise MontageError(f"{where}: `{key}` is a number of seconds of the clip")
        zoom = item.get("zoom", 1.0)
        if not _number(zoom):
            raise MontageError(f"{where}: `zoom` is a number, 1.0 for the whole frame")
        focus = item.get("focus", [0.5, 0.5])
        if not (isinstance(focus, list) and len(focus) == 2 and all(map(_number, focus))):
            raise MontageError(f"{where}: `focus` is [x, y], each from 0 to 1")
        cuts.append(
            Cut(
                item["clip"],
                float(item["in"]),
                float(item["out"]),
                float(zoom),
                (float(focus[0]), float(focus[1])),
            )
        )
    return cuts


def footage_folder(project_root: Path, copy: dict) -> Path:
    """The footage folder of the post, from `footage` of copy.json. Raises MontageError without
    it or when it is not a folder."""
    footage = copy.get("footage")
    if not isinstance(footage, str) or not footage:
        raise MontageError(
            "copy.json has no `footage`: the folder of the clips, relative to the project root"
        )
    folder = project_root / footage
    if not folder.is_dir():
        raise MontageError(f"the footage folder {footage} is missing in {project_root}")
    return folder


def clip_seconds(clip: Path) -> float:
    """How long `clip` lasts, in seconds."""
    return media_probe.duration(clip)


def cut_problems(project_root: Path, copy: dict, cuts: list[Cut]) -> list[str]:
    """What keeps `cuts` from being assembled, one line each, naming the cut (from 1) and its
    clip: the footage folder missing, a clip missing, `in` not before `out`, `out` past the end of
    the clip, a zoom under 1, a focus outside 0-1."""
    try:
        folder = footage_folder(project_root, copy)
    except MontageError as error:
        return [str(error)]
    problems = []
    lengths: dict[str, float] = {}
    for n, cut in enumerate(cuts, start=1):
        where = f"cut {n} ({cut.clip})"
        clip = folder / cut.clip
        if not clip.is_file():
            problems.append(f"{where}: {cut.clip} is not in {copy['footage']}")
            continue
        if cut.start < 0 or cut.start >= cut.end:
            problems.append(f"{where}: in {cut.start} is not before out {cut.end}")
        else:
            if cut.clip not in lengths:
                lengths[cut.clip] = clip_seconds(clip)
            if cut.end > lengths[cut.clip] + SLACK:
                problems.append(
                    f"{where}: out {cut.end} is past the end of the clip"
                    f" ({lengths[cut.clip]:.2f} s)"
                )
        if cut.zoom < 1:
            problems.append(f"{where}: zoom {cut.zoom} is under 1, a punch-in only goes closer")
        if not all(0 <= value <= 1 for value in cut.focus):
            problems.append(f"{where}: focus {list(cut.focus)} is outside 0-1")
    return problems


@functools.cache
def has_tonemap() -> bool:
    """Whether the ffmpeg on PATH has zscale and tonemap, for a true HDR tone mapping."""
    found = media_probe.filters()
    return all(re.search(rf"\s{name}\s", found) for name in ("zscale", "tonemap"))


def _to_sdr(transfer: str) -> str:
    """The filters that bring a video of `transfer` to SDR bt709, ending with a comma; none for
    SDR. Without zscale the gamut is converted only: HLG stays watchable, PQ looks flatter."""
    if transfer not in HDR:
        return ""
    if has_tonemap():
        return (
            "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
            "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,"
        )
    return "colorspace=all=bt709:iall=bt2020:itrc=bt2020-10:fast=1,"


def _frames(cut: Cut) -> int:
    """How many frames the cut lasts on the 30 fps timeline, at least one."""
    return max(1, round(cut.seconds * FPS))


def _video(cut: Cut, transfer: str, frames: int) -> str:
    """The video of one cut: tone-mapped if HDR, the largest 9:16 window cropped by `zoom`
    around `focus`, at 1080×1920 and 30 fps, exactly `frames` frames."""
    fx, fy = cut.focus
    z = f"{cut.zoom:g}"
    crop = (
        f"crop=w='trunc(min(iw,ih*9/16)/{z}/2)*2':h='trunc(min(ih,iw*16/9)/{z}/2)*2'"
        f":x='clip({fx:g}*iw-ow/2,0,iw-ow)':y='clip({fy:g}*ih-oh/2,0,ih-oh)'"
    )
    return (
        f"[0:v]{_to_sdr(transfer)}{crop},scale={WIDTH}:{HEIGHT}:flags=lanczos,fps={FPS},"
        f"setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=1,"
        f"trim=end_frame={frames},setpts=PTS-STARTPTS[v]"
    )


def _audio(source: str, seconds: float) -> str:
    """The audio of one cut, mono 48 kHz, exactly `seconds` long, faded in and out."""
    fade = min(FADE, seconds / 4)
    return (
        f"[{source}]aformat=sample_fmts=s16:sample_rates={RATE}:channel_layouts=mono,"
        f"apad=whole_dur={seconds:.6f},atrim=end={seconds:.6f},asetpts=PTS-STARTPTS,"
        f"afade=t=in:d={fade:g},afade=t=out:st={seconds - fade:.6f}:d={fade:g}[a]"
    )


SDR_TAGS = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]


def _segment(clip: Path, cut: Cut, target: Path) -> float:
    """One cut encoded alone as `target` (H.264 and PCM, frame-exact); its seconds."""
    frames = _frames(cut)
    seconds = frames / FPS
    audio = media_probe.has_stream(clip, "a")
    inputs = ["-ss", f"{cut.start:.6f}", "-t", f"{seconds + 0.1:.6f}", "-i", str(clip)]
    if not audio:
        inputs += ["-f", "lavfi", "-t", f"{seconds:.6f}", "-i", f"anullsrc=r={RATE}:cl=mono"]
    video = _video(cut, media_probe.color_transfer(clip), frames)
    graph = f"{video};{_audio('0:a' if audio else '1:a', seconds)}"
    media_probe.run(
        ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph,
         "-map", "[v]", "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p",
         "-r", str(FPS), *SDR_TAGS, "-map", "[a]", "-c:a", "pcm_s16le", "-ar", str(RATE),
         str(target)]
    )  # fmt: skip
    return seconds


def _stamp(post_folder: Path, folder: Path, cuts: list[Cut]) -> dict:
    """What the assembly depends on: cuts.json, the size and mtime of each clip, the engine."""
    clips = {}
    for name in sorted({cut.clip for cut in cuts}):
        info = (folder / name).stat()
        clips[name] = [info.st_size, info.st_mtime_ns]
    digest = hashlib.sha256((post_folder / CUTS).read_bytes()).hexdigest()
    return {"cuts": digest, "clips": clips, "engine": engine_version()}


def assemble(project_root: Path, post_folder: Path, renders_folder: Path, copy: dict) -> Assembly:
    """The cuts of the post assembled into `<renders>/<id>/montage/footage.mp4` and
    `<post>/voices/voice.wav`, the id being the name of the post folder. Unchanged cuts.json,
    clips and engine: the files already there, not encoded again. Raises MontageError on the
    problems of load_cuts and cut_problems, before encoding anything."""
    cuts = load_cuts(post_folder)
    problems = cut_problems(project_root, copy, cuts)
    if problems:
        raise MontageError("\n".join(problems))
    folder = footage_folder(project_root, copy)
    target = renders_folder / post_folder.name / "montage"
    footage, voice = target / "footage.mp4", post_folder / VOICES / VOICE
    stamp_file = target / "stamp.json"
    stamp = _stamp(post_folder, folder, cuts)
    if stamp_file.is_file() and footage.is_file() and voice.is_file():
        kept = json.loads(stamp_file.read_text())
        if kept.get("source") == stamp:
            return Assembly(footage, voice, kept["seconds"])
    work = target / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    voice.parent.mkdir(parents=True, exist_ok=True)
    stamp_file.unlink(missing_ok=True)
    seconds = 0.0
    segments = []
    for n, cut in enumerate(cuts, start=1):
        segment = work / f"cut-{n:03}.mkv"
        seconds += _segment(folder / cut.clip, cut, segment)
        segments.append(segment)
    listing = work / "cuts.txt"
    listing.write_text("".join(f"file '{segment.name}'\n" for segment in segments))
    media_probe.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-filter_complex", f"[0:a]{CLEAN},asplit=2[f][w]",
         "-map", "0:v", "-c:v", "copy", "-map", "[f]", "-c:a", "aac", "-b:a", "192k",
         "-ar", str(RATE), "-movflags", "+faststart", str(footage),
         "-map", "[w]", "-c:a", "pcm_s16le", "-ar", str(RATE), "-ac", "1", str(voice)]
    )  # fmt: skip
    shutil.rmtree(work, ignore_errors=True)
    seconds = round(seconds, 6)
    stamp_file.write_text(json.dumps({"source": stamp, "seconds": seconds}, indent=2) + "\n")
    return Assembly(footage, voice, seconds)


SILENCE = re.compile(r"silence_(start|end): (-?[\d.]+)")


def silences(
    clip: Path,
    noise_db: float = -38,
    min_silence: float = 0.32,
    pad_in: float = 0.07,
    pad_out: float = 0.10,
    merge_gap: float = 0.06,
) -> list[tuple[float, float]]:
    """The speech ranges of `clip`, in seconds: what lies between the silences ffmpeg's
    silencedetect finds (under `noise_db` dB for at least `min_silence` s), each range starting
    `pad_in` before the voice and ending `pad_out` after it, ranges closer than `merge_gap`
    merged, those shorter than 0.05 s dropped."""
    log = media_probe.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-vn", "-i", str(clip),
         "-af", f"silencedetect=n={noise_db:g}dB:d={min_silence:g}", "-f", "null", "-"]
    ).stderr  # fmt: skip
    length = clip_seconds(clip)
    quiet: list[list[float]] = []
    for kind, value in SILENCE.findall(log):
        if kind == "start":
            quiet.append([max(0.0, float(value)), length])
        elif quiet:
            quiet[-1][1] = float(value)
    ranges: list[list[float]] = []
    cursor = 0.0
    for start, end in quiet:
        if start - cursor > 0.05:
            ranges.append([cursor, min(length, start + pad_out)])
        cursor = length if end >= length else max(cursor, end - pad_in)
    if length - cursor > 0.05:
        ranges.append([cursor, length])
    merged: list[list[float]] = []
    for start, end in ranges:
        if merged and start - merged[-1][1] < merge_gap:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(round(start, 3), round(end, 3)) for start, end in merged]


def clips(folder: Path) -> list[Path]:
    """The clips of a footage folder, by name."""
    return sorted(path for path in folder.iterdir() if path.suffix.lower() in MEDIA)
