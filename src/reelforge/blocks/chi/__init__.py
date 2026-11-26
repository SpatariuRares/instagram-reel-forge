"""Chi («who»): the name of the company and what it does, in the tilted card, on `chiaro`. In the
reel the name slams in, the lines come one at a time and the key fact (`what_key`) gets the
highlighter, while the presenter explains and then points."""

from reelforge.texts import reading_scene

from .. import Block, Sound, variable

# Name and what it does stay on screen long enough to be read, from 5 to 7.5 seconds.
WHO_SECONDS = (5, 7.5)


def who_seconds(who: str) -> float:
    """How long the «who» scene lasts, with the name and what it does."""
    return reading_scene(who, WHO_SECONDS)


BLOCK = Block(
    name="chi",
    theme="chiaro",
    once=True,
    variables=(
        variable("name", "{{text:label_name}}", "Pedalia"),
        variable(
            "what",
            "{{text:label_what}}",
            "Pedalia progetta borse da bici modulari che si agganciano in un gesto e passano "
            "dalla bici allo zaino senza attrezzi.",
        ),
        variable("what_key", "{{text:label_what_key}}", "in un gesto"),
        variable("emoji", "{{text:label_sector_emoji}}", "🚲"),
        variable("tag_who", "{{text:label_tag_who}}", "{{text:tag_who}}"),
    ),
    poses=("explain", "point"),
    seconds=lambda slide, post: who_seconds(f"{post['name']} {post['what']}"),
    # The beat of the name and the one of the pose change.
    sounds=(
        Sound("sfx-name", "assets/sfx/impact-bass-1.mp3", 2.1, 0.6, 6, at=0.1, hf_id="hf-8qog"),
        Sound("sfx-pose", "assets/sfx/pop.mp3", 0.72, 0.6, 11, at=2.8, hf_id="hf-m7q3"),
    ),
    # The presenter changes pose halfway between the card and the stamp: her sound follows.
    offsets=lambda seconds: {"sfx-pose": seconds / 2 - 0.45},
)
