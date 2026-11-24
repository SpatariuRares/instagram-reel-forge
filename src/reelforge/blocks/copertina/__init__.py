"""Copertina: la prima slide di una spiegazione. La grafica di sfondo del brand pack
(assets/art.svg, se ne ha una), la presentatrice che saluta e l'aggancio, su lime; nel reel la
risposta dell'aggancio entra una parola alla volta. Sempre la prima."""

from .. import Block, variable

# Nel reel la copertina dura sempre 3 secondi, qualunque sia l'aggancio.
SECONDS = 3

BLOCK = Block(
    name="copertina",
    once=True,
    variables=(
        variable(
            "hook_text",
            "Aggancio, senza emoji",
            "Equity, stock option, vesting? Tre parole, zero panico.",
        ),
        variable("emoji", "Emoji del tema", "📚"),
        variable("tag_hook", "Etichetta del gancio", "Da sapere"),
    ),
    poses=("greet",),
    seconds=lambda slide, post: SECONDS,
)
