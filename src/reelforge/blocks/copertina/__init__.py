"""Copertina («cover»): the first slide of an explainer. The background art of the brand pack
(assets/art.svg, if it has one), the presenter waving and the hook, on lime; in the reel the
answer of the hook comes in one word at a time. Always the first."""

from .. import Block, Sound, variable

# In the reel the cover always lasts 3 seconds, whatever the hook.
SECONDS = 3

BLOCK = Block(
    name="copertina",
    once=True,
    variables=(
        variable(
            "hook_text",
            "{{text:label_hook_text}}",
            "Equity, stock option, vesting? Tre parole, zero panico.",
        ),
        variable("emoji", "{{text:label_topic_emoji}}", "📚"),
        variable("tag_hook", "{{text:label_tag_hook}}", "{{text:tag_hook}}"),
    ),
    poses=("greet",),
    seconds=lambda slide, post: SECONDS,
    # The «pop» of the sticker.
    sounds=(Sound("sfx-sticker", "assets/sfx/pop.mp3", 0.72, 0.7, 5, at=2.2, hf_id="hf-1tf1"),),
)
