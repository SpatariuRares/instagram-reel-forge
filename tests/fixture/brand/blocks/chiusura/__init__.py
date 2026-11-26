"""Chiusura («closing»), the block of the test brand pack: the last slide of an explainer, the
«follow us» with the presenter cheering, on `tenue`. Always the last."""

from reelforge.api import Block, Sound

# In the reel the closing always lasts 3 seconds.
SECONDS = 3

BLOCK = Block(
    name="chiusura",
    once=True,
    poses=("celebrate",),
    seconds=lambda slide, post: SECONDS,
    # The «pop» of the closing.
    sounds=(Sound("sfx-end", "assets/sfx/pop.mp3", 0.72, 0.7, 6, at=0.4, hf_id="hf-lrfg"),),
)
