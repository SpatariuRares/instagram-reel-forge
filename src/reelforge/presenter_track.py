"""The Presenter track file, next to voice.wav in the voices folder of the post: this module
writes it (the presenter track step, visemes.py, hands it the viseme frames, the bob, the pose
changes and the blinks), reads it back and checks its version. Render reads it (attached) to lip
sync the talking poses; without it the presenter stays still. For each reel scene the Scene Plan
composer asks it for the talking data (talking_scene): the visemes, the bob, the pose changes and
the blinks within the scene, with their rules: the cover and closing poses are fixed, and no
blink falls on a pose change.

    presenter-track.json
    {"version": 1,
     "mouth": {"rate": 15, "lead": 0.03, "visemes": ["rest", "rest", "closed", "open", …]},
     "bob": {"rate": 15, "envelope": [0, 0, 0.42, 0.61, …]},
     "poses": [[3.5, "point"], …],
     "blink": {"duration": 0.11, "times": [1.9, 5.32, …]}}

One viseme per frame of the mouth (frame i shown from i/rate - lead), one level of the talking
bob per frame (frame i at i/rate), the pose changes inside the scenes (pose_track.py) and the
blinks (blinks.py). Each later feature of the track gets its own top-level key, and a track
without it reads without it; `version` changes only for a format render can no longer read. If
the audio or its timings are redone, the step is run again: render stops on a track older than
voice.wav or timings.json."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from . import blinks, brand
from .blinks import Blink
from .brand import Presenter
from .paths import post_folder
from .presenter import REST, VISEMES, Talking, fixed_poses, outfit_of, talking
from .voiceover import FOLDER, Voiceover, file_names

# The file, next to voice.wav, and the version of its format render reads.
FILE = "presenter-track.json"
VERSION = 1
# The key of the blinks.
BLINK = "blink"


@dataclass(frozen=True)
class Track:
    """The presenter track: one viseme per frame of the mouth, frame i from i/mouth_rate - lead
    seconds, and one level of the talking bob per frame, frame i at i/bob_rate seconds."""

    mouth_rate: float
    lead: float
    visemes: tuple[str, ...]
    bob_rate: float
    bob: tuple[float, ...]
    # The blinks (blinks.py): how long one lasts and when each starts, in seconds; none in a
    # track without them.
    blink_duration: float = 0.0
    blinks: tuple[float, ...] = ()
    # The pose changes (pose_track.py), each (time in the reel, pose), in time order.
    poses: tuple[tuple[float, str], ...] = ()


def write(folder: Path, track: Track) -> Path:
    """The track written in the voices folder `folder`, as one line of JSON; the same track gives
    the same file, byte for byte."""
    data = {
        "version": VERSION,
        "mouth": {"rate": track.mouth_rate, "lead": track.lead, "visemes": list(track.visemes)},
        "bob": {"rate": track.bob_rate, "envelope": list(track.bob)},
        "poses": [[at, pose] for at, pose in track.poses],
        BLINK: {"duration": track.blink_duration, "times": list(track.blinks)},
    }
    target = folder / FILE
    target.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    return target


def attached(cf: str, content: Path, voiceover: Voiceover | None) -> Voiceover | None:
    """The Voiceover of the post `cf` with its presenter track, if the step wrote one."""
    if voiceover is None:
        return None
    track = read(cf, post_folder(cf, content) / FOLDER)
    return Voiceover(voiceover.wav, voiceover.seconds, voiceover.starts, track)


def read(cf: str, folder: Path) -> Track | None:
    """The presenter track of the post `cf` in its voices folder `folder`; None without it.
    Stops if it is older than voice.wav or timings.json (the audio or its timings, whose words
    place the pose changes, were redone after it) or if it is not a track of this version."""
    file = folder / FILE
    if not file.is_file():
        return None
    names = file_names()
    for source in (folder / names.wav, folder / names.timings):
        if file.stat().st_mtime < source.stat().st_mtime:
            sys.exit(
                f"{cf}: {file} is older than {source.name}: run `reelforge presenter-track {cf}`"
                " again"
            )
    try:
        track = decoded(json.loads(file.read_text()))
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(
            f"{cf}: {file} is not a presenter track ({error}): run `reelforge presenter-track {cf}`"
        )
    unknown = sorted(set(track.visemes) - {REST, *VISEMES})
    if unknown or track.mouth_rate <= 0 or track.bob_rate <= 0:
        sys.exit(f"{cf}: {file} is not a presenter track: run `reelforge presenter-track {cf}`")
    return track


def decoded(data: dict) -> Track:
    """The track of the JSON `data`; raises ValueError, KeyError or TypeError if it is not one of
    this version."""
    if data["version"] != VERSION:
        raise ValueError(f"version {data['version']!r}, not {VERSION}")
    mouth, bob = data["mouth"], data["bob"]
    duration, times = blinks_of(data.get(BLINK))
    return Track(
        float(mouth["rate"]),
        float(mouth["lead"]),
        tuple(mouth["visemes"]),
        float(bob["rate"]),
        tuple(float(level) for level in bob["envelope"]),
        duration,
        times,
        poses_of(data.get("poses", [])),
    )


def blinks_of(data) -> tuple[float, tuple[float, ...]]:
    """The duration and the times of the blinks of a track (its `blink` value); none without it.
    Raises ValueError, KeyError or TypeError on a malformed one."""
    if data is None:
        return 0.0, ()
    duration = data["duration"]
    times = data["times"]
    if not isinstance(duration, int | float) or isinstance(duration, bool) or duration <= 0:
        raise ValueError(f"blink.duration {duration!r}")
    if not isinstance(times, list) or not all(
        isinstance(t, int | float) and not isinstance(t, bool) for t in times
    ):
        raise ValueError(f"blink.times {times!r}")
    return float(duration), tuple(float(t) for t in times)


def poses_of(poses: list) -> tuple[tuple[float, str], ...]:
    """The pose changes of a track: each change as (time in the reel, pose), in time order;
    raises ValueError or TypeError if it is not one."""
    changes = tuple((round(float(at), 2), str(pose)) for at, pose in poses)
    if any(type(pose) is not str for _, pose in poses):
        raise ValueError("a pose change without the name of its pose")
    if any(b[0] < a[0] for a, b in pairwise(changes)):
        raise ValueError("pose changes not in time order")
    return changes


@dataclass(frozen=True)
class TalkingScene:
    """The talking presenter of one scene, resolved from the presenter track: her talking pose
    (its size in pixels and its mouth patches, where they go on the pose as it is on disk); the
    visemes as changes, each (time in the reel, viseme), the first at the start of the scene,
    `rest` showing the pose's own mouth; the talking bob, one (time in the reel, level from 0 to
    1) per frame of `bob_frame` seconds. Times in hundredths of a second."""

    pose: Talking
    visemes: tuple[tuple[float, str], ...]
    bob_frame: float
    bob: tuple[tuple[float, float], ...]
    # The pose changes inside the scene (pose_track.py), each (time in the reel, talking pose
    # with its size and its mouths); none: she keeps her pose.
    poses: tuple[tuple[float, Talking], ...] = ()
    # The blinks of the scene, if her pose has an eyelid patch and the track has blinks.
    blink: Blink | None = None


def talking_scene(
    post: dict, slide: dict, start: float, seconds: float, track: Track
) -> TalkingScene | None:
    """The talking data of the scene of `slide` from `start` for `seconds`: her visemes, her bob,
    her pose changes and her blinks within the scene, if the slide shows her in a talking pose of
    the post's outfit; otherwise None, and she stays still."""
    presenter = brand.current().presenter
    if presenter is None or slide.get("presenter", True) is False or "pose" not in slide:
        return None
    outfit = outfit_of(post, presenter)
    pose = talking(presenter, outfit, slide["pose"])
    if pose is None:
        return None
    end = round(start + seconds, 2)
    changes = [
        (max(0.0, round(i / track.mouth_rate - track.lead, 2)), viseme)
        for i, viseme in enumerate(track.visemes)
        if i == 0 or viseme != track.visemes[i - 1]
    ]
    first = next((viseme for at, viseme in reversed(changes) if at <= start), "rest")
    visemes = ((start, first), *((at, v) for at, v in changes if start < at < end))
    times = ((round(i / track.bob_rate, 2), level) for i, level in enumerate(track.bob))
    bob = tuple((at, level) for at, level in times if start <= at < end)
    poses = pose_changes(presenter, outfit, pose.pose, start, end, track)
    return TalkingScene(
        pose,
        visemes,
        round(1 / track.bob_rate, 4),
        bob,
        poses,
        scene_blinks(presenter, outfit, pose.pose, poses, start, seconds, track),
    )


def pose_changes(
    presenter: Presenter, outfit: str, own: str, start: float, end: float, track: Track
) -> tuple[tuple[float, Talking], ...]:
    """The changes of the pose track inside the scene from `start` to `end` whose presenter is in
    the talking pose `own`: only to the other talking poses of the outfit, never in or to the
    cover and closing poses, which keep their meaning."""
    fixed = fixed_poses(presenter)
    if own in fixed:
        return ()
    changes, current = [], own
    for at, name in track.poses:
        if not start < at < end or name == current or name in fixed:
            continue
        if (pose := talking(presenter, outfit, name)) is not None:
            changes.append((at, pose))
            current = name
    return tuple(changes)


def scene_blinks(
    presenter: Presenter,
    outfit: str,
    own: str,
    changes: tuple[tuple[float, Talking], ...],
    start: float,
    seconds: float,
    track: Track,
) -> Blink | None:
    """The blinks of the track that fall in the scene while she is in a talking pose with an
    eyelid patch, hers or one she switches to (blinks.py), never within blinks.AWAY of one of her
    pose changes, where she changes; None if there are none."""
    if not track.blinks:
        return None
    poses = ((start, own), *((at, pose.pose) for at, pose in changes))
    found = {name: blinks.eyelids(presenter, outfit, name) for _, name in poses}
    patches = {name: patch for name, patch in found.items() if patch is not None}
    duration = track.blink_duration
    times = tuple(
        t for t in track.blinks if not any(on_change(t, duration, at) for at, _ in changes)
    )
    return blinks.in_scene(patches, duration, times, start, seconds, poses)


def on_change(at: float, duration: float, change: float) -> bool:
    """Whether a blink from `at` lasting `duration` falls on the moment `change` where the
    presenter changes (a scene start or a pose change): it starts or ends within blinks.AWAY of
    it. The one rule the track step (blinks.track) and each scene (scene_blinks) follow."""
    return abs(at - change) <= blinks.AWAY or abs(at + duration - change) <= blinks.AWAY
