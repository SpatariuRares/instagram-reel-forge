"""Chiusura, il blocco del brand pack di prova: l'ultima slide di una spiegazione, il «seguici»
con la presentatrice che festeggia, su tenue. Sempre l'ultima."""

from reelforge.api import Block

# Nel reel la chiusura dura sempre 3 secondi.
SECONDS = 3

BLOCK = Block(
    name="chiusura",
    once=True,
    poses=("celebrate",),
    seconds=lambda slide, post: SECONDS,
)
