"""Fatto («fact»): a research fact in large type, like a quote, with its source. Carousel only."""

from .. import Block

BLOCK = Block(name="fatto", themes=("tenue", "chiaro", "lime", "nero"), fields=("text", "source"))
