"""The checks on a rendered reel: its audio level, then its motion. They read the reel through a
media probe (media_probe.py) and the facts of its Scene Plan, and return the problems; `render`
stops on them.

A silent reel (no music in the brand pack and no Voiceover) keeps the level of its project
effects: only its peak is checked. Without an audio stream only the motion check applies. When
the level fails, the motion is not measured."""

from dataclasses import dataclass
from pathlib import Path

from . import loudness, motion
from .compose import ReelPlan
from .media_probe import MediaProbe


@dataclass(frozen=True)
class ReelFacts:
    music: Path | None  # the source of the music track of the reel, None without one
    voiced: bool  # the reel has its Voiceover
    target: float = loudness.TARGET  # the level of its model, in LUFS (Model.loudness)


def facts(plan: ReelPlan) -> ReelFacts:
    """The facts of the reel from its Scene Plan alone: its music source, whether it has a
    Voiceover and the level of its model."""
    music = Path(plan.music.src) if plan.music else None
    return ReelFacts(music, plan.voiceover is not None, plan.loudness)


def silent(track: Path | None, probe: MediaProbe) -> bool:
    """A music track with no sound: the stand-in of a brand pack without music (assets.music),
    or no track at all."""
    return track is None or probe.loudness(track).peak == float("-inf")


def problems(reel: Path, audio: ReelFacts, probe: MediaProbe) -> list[str]:
    """What fails, given the `audio` facts of the reel: a heading naming the check, then one line
    per problem; empty if it passes."""
    if not probe.has_audio(reel):
        level = []
    elif not audio.voiced and silent(audio.music, probe):
        level = loudness.problems(probe.loudness(reel), music=False)
    else:
        level = loudness.problems(probe.normalize(reel, audio.target), target=audio.target)
    if level:
        return ["audio off level (reelforge/loudness.py)", *level]
    slow = motion.problems(probe.motion(reel))
    if slow:
        return ["too slow (reelforge/motion.py)", *slow]
    return []
