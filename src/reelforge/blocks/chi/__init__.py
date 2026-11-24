"""Chi: il nome della startup e cosa fa, nella card inclinata, su chiaro. Nel reel il nome che
sbatte, le righe una alla volta e il fatto forte (`what_key`) con l'evidenziatore, mentre la
presentatrice spiega e poi indica."""

from auxio_social.texts import reading_scene

from .. import Block, variable

# Nome e cosa fa restano in scena il tempo di leggerli, da 5 a 7,5 secondi.
WHO_SECONDS = (5, 7.5)


def who_seconds(who: str) -> float:
    """Quanto dura la scena «Chi è», col nome e cosa fa."""
    return reading_scene(who, WHO_SECONDS)


BLOCK = Block(
    name="chi",
    theme="chiaro",
    once=True,
    variables=(
        variable("name", "Nome della startup", "Pedalia"),
        variable(
            "what",
            "Cosa fa",
            "Pedalia progetta borse da bici modulari che si agganciano in un gesto e passano "
            "dalla bici allo zaino senza attrezzi.",
        ),
        variable("what_key", "Il fatto forte, parole di cosa fa (facoltativo)", "in un gesto"),
        variable("emoji", "Emoji del settore", "🚲"),
        variable("tag_who", "Etichetta di chi è", "Chi è"),
    ),
    poses=("explain", "point"),
    seconds=lambda slide, post: who_seconds(f"{post['name']} {post['what']}"),
    # La presentatrice cambia posa a metà tra la card e il timbro: il suo suono la segue.
    sounds=lambda seconds: {"sfx-pose": seconds / 2 - 0.45},
)
