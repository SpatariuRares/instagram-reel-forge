"""The blinks of the talking presenter. The presenter track step (visemes.py) adds the blink
times to the presenter track, under its own key:

    "blink": {"duration": 0.11, "times": [1.9, 5.32, 8.4, …]}

the first between 1.5 and 2.5 s, then one every 2.7 to 4.9 s, the first and the intervals drawn
from a seed taken from the post (its name), so the same post always blinks at the same times and
two posts do not blink alike; a blink that would fall within 0.3 s of the start of a scene or of
a change of pose (pose_track.py), where the presenter changes, moves to just after it, and none
falls in the last half second. Standard library only: render reads the times, it draws nothing.

A talking pose blinks only if its fit file has an eyelid patch (`reelforge eyelids`, eyelids.py):

    "eyelids": {"file": "eyelids/explain.png", "sheet": "eyelid-sheet-explain.png",
                "scale": 0.5, "match": 0.97, "x": 96, "y": 52, "w": 63, "h": 22}

in pose pixels, as the mouths. Each scene of the Scene Plan with such a pose gets the blinks that
fall in it (Blink); the others are unchanged.

The blink loop (first blink, duration, the 0.3 s away from a change of pose, the last half second)
is derived from build-presenter.py of Talking Explainer
(https://github.com/brewed-ops/talking-explainer), MIT License, Copyright (c) 2026 Kenneth Villar
(docs/licenses/talking-explainer.txt); here its fixed first blink and cycle of intervals are
drawn from the seed.
"""

import json
import random
import sys
from dataclasses import dataclass

from .brand import Presenter

# The key of the blinks in the presenter track.
KEY = "blink"
# When the first blink may come, the shortest and longest interval between two, how long a blink
# lasts, how far from the start of a scene and from the end of the Voiceover, in seconds.
FIRST = (1.5, 2.5)
SHORTEST, LONGEST = 2.7, 4.9
DURATION = 0.11
AWAY = 0.3
LAST = 0.5


@dataclass(frozen=True)
class Eyelids:
    """The eyelid patch of a talking pose: the pose, its image in the reel project and its box on
    the pose PNG as it is on disk (not mirrored), in pose pixels."""

    pose: str
    src: str
    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class Blink:
    """The blinks of the presenter in a scene: the eyelid patches of the poses she blinks in, how
    long a blink lasts and each blink as (when it starts, in seconds in the reel, the pose she is
    in then, whose eyelids show)."""

    eyelids: tuple[Eyelids, ...]
    duration: float
    times: tuple[tuple[float, str], ...]


def track(seed: str, seconds: float, starts: tuple[float, ...]) -> dict:
    """The blinks of the presenter track of a Voiceover of `seconds` whose scenes start or whose
    presenter changes pose at `starts`, drawn from `seed` (the post)."""
    draw = random.Random(seed)
    times = []
    at = round(draw.uniform(*FIRST), 2)
    while at < seconds - LAST:
        near = [s for s in starts if abs(at - s) <= AWAY or abs(at + DURATION - s) <= AWAY]
        if near:  # moved just after the start of the scene, not dropped
            at = round(max(near) + AWAY + 0.01, 2)
            continue
        times.append(at)
        at = round(at + draw.uniform(SHORTEST, LONGEST), 2)
    return {"duration": DURATION, "times": times}


def read(data) -> tuple[float, tuple[float, ...]]:
    """The duration and the times of the blinks of a presenter track (its `blink` value); none
    without it. Raises ValueError, KeyError or TypeError on a malformed one."""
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


def eyelids(presenter: Presenter, outfit: str, pose: str) -> Eyelids | None:
    """The eyelid patch of the talking pose `pose` of the outfit, from its fit file; None if it
    has none. Stops on an eyelid entry it cannot read."""
    file = presenter.fit_file(outfit, pose)
    try:
        box = json.loads(file.read_text()).get("eyelids")
        if box is None:
            return None
        return Eyelids(
            pose,
            f"assets/presenter/{box['file']}",
            float(box["x"]),
            float(box["y"]),
            float(box["w"]),
            float(box["h"]),
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"{file}: not an eyelid fit ({error}): cut it again with `reelforge eyelids`")


def blinked(
    patches: dict[str, Eyelids],
    duration: float,
    times: tuple[float, ...],
    start: float,
    seconds: float,
    poses: tuple[tuple[float, str], ...],
) -> Blink | None:
    """The blinks of the scene from `start` for `seconds` whose presenter is in the poses `poses`
    (each (from when, pose), the first at the start): those of the track that start and end in
    it while she is in a pose with eyelids (`patches`, by pose); None if there are none."""
    end = start + seconds

    def shown(at: float) -> str:
        return [pose for since, pose in poses if since <= at][-1]

    inside = tuple(
        (t, pose)
        for t in times
        if start <= t and t + duration < end and (pose := shown(t)) in patches
    )
    if not inside:
        return None
    used = dict.fromkeys(pose for _, pose in inside)
    return Blink(tuple(patches[pose] for pose in used), duration, inside)
