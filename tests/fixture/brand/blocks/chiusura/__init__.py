"""Chiusura («closing»), the block of the test brand pack: the last slide of an explainer, the
«follow us» with the presenter cheering, on `tenue`. Always the last."""

from reelforge.api import Block

# In the reel the closing always lasts 3 seconds.
SECONDS = 3

BLOCK = Block(
    name="chiusura",
    once=True,
    poses=("celebrate",),
    seconds=lambda slide, post: SECONDS,
)
