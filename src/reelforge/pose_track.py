"""The pose changes of the presenter track: inside each voiced scene whose presenter is in a
talking pose, the presenter track step (visemes.py) makes her switch to another talking pose of
the post's outfit every 2 to 4 seconds, on the start of a word, a little before it, so the
gesture lands with the word. The words come from the optional word timings of timings.json (the
`voice` skill writes them when its Transcription Provider times words); without them the changes
are evenly spaced inside the scene. The cover and closing poses (`greet`, `celebrate`) keep their
meaning: a scene in one of them never changes and she never switches to them. The track gets
the changes as a top-level key:

    "poses": [[3.5, "indica"], [6.1, "pensa"], …]

each [time in the reel, in seconds, talking pose], in time order. Same post and same timings,
same changes: the choices come from a seed made of the post's name and the scene.

Derived from presenter-track.json and set-presenter.py of Talking Explainer
(https://github.com/brewed-ops/talking-explainer), MIT License, Copyright (c) 2026 Kenneth Villar
(docs/licenses/talking-explainer.txt): a pose change every 2-4 seconds, on a word start minus
about 0.1 s, only among the talking poses. Here the words come from the timings and the poses
are drawn, not hand-picked on cue words.
"""

import random
from pathlib import Path

from . import brand
from .content import composed
from .models import model_of
from .paths import post_folder
from .presenter import fixed_poses
from .voiceover import FOLDER, Voiceover, file_names, length, starts_of, word_starts

# A pose holds at least this long and, where the words allow it, at most this long.
HOLD, LONGEST = 2.0, 4.0
# The change comes this much before the start of its word.
CUE = 0.1
# Without word timings, a change about this often.
EVERY = 3.0


def poses(cf: str, content: Path) -> list[list]:
    """The pose track of the post `cf`: its changes as [time in the reel, pose]; none without a
    presenter or without at least two talking poses of the outfit that are not the cover's or
    the closing's."""
    presenter = brand.current().presenter
    if presenter is None:
        return []
    post = composed(cf, content)
    fixed = fixed_poses(presenter)
    outfit = post.get("outfit", presenter.base_outfit)
    pool = [pose for pose in presenter.talking.get(outfit, ()) if pose not in fixed]
    if len(pool) < 2:
        return []
    scenes = model_of(post).reel(post)
    folder = post_folder(cf, content) / FOLDER
    names = file_names()
    wav, timings = folder / names.wav, folder / names.timings
    seconds = length(wav)
    starts = starts_of(timings, seconds)
    cues = [round(at - CUE, 2) for at in word_starts(timings)]
    track = []
    windows = zip(starts, Voiceover(wav, seconds, starts).scene_ends(), strict=True)
    for n, ((start, end), slide) in enumerate(zip(windows, scenes, strict=False)):
        pose = slide.get("pose")
        if slide.get("presenter", True) is False or pose not in pool:
            continue
        start, end = round(start, 2), round(end, 2)
        inside = [at for at in cues if start < at < end]
        choice = random.Random(f"{cf}:{n}")
        times = on_words(start, end, inside, choice) if inside else evenly(start, end)
        for at in times:
            pose = choice.choice([other for other in pool if other != pose])
            track.append([at, pose])
    return track


def on_words(start: float, end: float, cues: list[float], choice: random.Random) -> list[float]:
    """The changes of a scene on the word cues `cues`: each 2 to 4 seconds after the one before
    (the scene start for the first), the nearest cue to a drawn moment; past a stretch without
    words, the first cue after it. The last pose holds at least 2 seconds too."""
    times, last = [], start
    while True:
        fits = [at for at in cues if round(at - last, 2) >= HOLD and round(end - at, 2) >= HOLD]
        if not fits:
            return times
        aim = last + choice.uniform(HOLD, LONGEST)
        near = [at for at in fits if round(at - last, 2) <= LONGEST]
        last = min(near, key=lambda at: (abs(at - aim), at)) if near else fits[0]
        times.append(last)


def evenly(start: float, end: float) -> list[float]:
    """The changes of a scene without word timings: the scene in equal parts of about 3
    seconds."""
    parts = round((end - start) / EVERY)
    return [round(start + k * (end - start) / parts, 2) for k in range(1, parts)]
