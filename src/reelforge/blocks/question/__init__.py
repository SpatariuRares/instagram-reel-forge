"""Domanda («question»): a single question, full page, before the answer. Carousel only."""

from .. import Block

BLOCK = Block(name="question", themes=("nero", "lime", "tenue", "chiaro"), fields=("question",))
