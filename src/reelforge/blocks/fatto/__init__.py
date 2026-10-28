"""Fatto: un fatto della ricerca in grande, come una citazione, con la sua fonte. Solo nel
carosello."""

from .. import Block

BLOCK = Block(name="fatto", themes=("tenue", "chiaro", "lime", "nero"), fields=("text", "source"))
