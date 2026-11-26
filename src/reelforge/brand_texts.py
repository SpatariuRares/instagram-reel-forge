"""The text part of the brand pack: the `[texts]` table of brand.toml, in the brand pack
folder declared in reelforge.toml (`folders.brand`). The engine has no texts of its own for the
captions: hashtags, caption closing, emoji, phrases to avoid and voice all come from here. The
other tables of the file (identity, style, presenter) are read by other modules.

    [texts]
    hashtags = ["#one", "#two"]       # fixed, at the end of every caption the engine composes
    closing = "Follow us!"            # the line before the hashtags
    emoji = true                      # false: no emoji in the captions
    avoid = ["outdated phrase"]       # phrases that never go out, ignoring case
    voice = "voice.md"                # voice and tone, relative to the brand pack, read by skills
    rules = ["package.module"]        # optional: the extra rules of the brand pack

The extension point is `rules`: Python modules importable by the project (on its module path, or in
a folder of `python_path` in reelforge.toml), each with one or both of these functions, called in
order:

    def hashtags(facts: dict, hashtags: list[str]) -> list[str]
        # the hashtags of the post, given its facts (facts.json) and those so far
    def caption_problems(caption: str, facts: dict) -> list[str]
        # why the caption of the post cannot go out, beyond the Instagram limits

A rule that only makes sense in one language (accents, spelling) reads the content language with
`reelforge.api.language()`.

It stops with `BrandError` if the file, a field or a rules module is missing: never a guessed
value."""

import importlib
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import ModuleType

from .brand import import_failure
from .config import project as config
from .texts import HASHTAG

FILE = "brand.toml"
# The functions a rules module can have: it needs at least one.
HOOKS = ("hashtags", "caption_problems")


class BrandError(Exception):
    """The brand pack is missing, unreadable or lacks a field: the message says which."""


@dataclass(frozen=True)
class Texts:
    hashtags: tuple[str, ...]
    closing: str
    emoji: bool
    avoid: tuple[str, ...]
    voice: Path
    rules: tuple[ModuleType, ...]

    def _hooks(self, name: str) -> list[Callable]:
        return [getattr(module, name) for module in self.rules if hasattr(module, name)]

    def hashtags_of(self, facts: dict) -> list[str]:
        """The hashtags of a post: the fixed ones, passed through the brand pack rules."""
        tags = list(self.hashtags)
        for rule in self._hooks("hashtags"):
            tags = rule(facts, tags)
        return tags

    def caption_problems(self, caption: str, facts: dict) -> list[str]:
        """The problems of the caption the brand pack rules report."""
        return [
            problem for rule in self._hooks("caption_problems") for problem in rule(caption, facts)
        ]


def load(folder: Path) -> Texts:
    """The text part of the brand pack in `folder`."""
    file = folder / FILE
    try:
        data = tomllib.loads(file.read_text())
    except FileNotFoundError as error:
        raise BrandError(f"{file} is missing: the brand pack declares its texts there") from error
    except tomllib.TOMLDecodeError as error:
        raise BrandError(f"{file}: not valid TOML ({error})") from error
    texts = data.get("texts")
    texts = texts if isinstance(texts, dict) else {}

    def fail(key: str, meaning: str) -> BrandError:
        return BrandError(f"{file}: texts.{key} is {meaning}")

    def strings(key: str, meaning: str, required: bool = True) -> tuple[str, ...]:
        value = texts.get(key, None if required else [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise fail(key, f"{meaning}, a list of non-empty strings")
        return tuple(value)

    hashtags = strings("hashtags", "the fixed hashtags")
    if not hashtags or any(not HASHTAG.fullmatch(tag) for tag in hashtags):
        raise fail("hashtags", "the fixed hashtags, at least one and each like «#word»")
    closing = texts.get("closing")
    if not isinstance(closing, str) or not closing.strip():
        raise fail("closing", "the closing of the caption, a non-empty string")
    emoji = texts.get("emoji")
    if not isinstance(emoji, bool):
        raise fail("emoji", "whether the captions have emoji, true or false")
    voice = texts.get("voice")
    if not isinstance(voice, str) or not (folder / voice).is_file():
        raise fail("voice", f"the file of voice and tone, which exists in {folder}")
    rules = []
    for name in strings("rules", "the modules of the extra rules", required=False):
        try:
            module = importlib.import_module(name)
        except ImportError as error:
            raise fail("rules", import_failure(name, error)) from error
        if not any(hasattr(module, hook) for hook in HOOKS):
            raise fail("rules", f"«{name}», a module with neither {' nor '.join(HOOKS)}")
        rules.append(module)
    return Texts(
        hashtags=hashtags,
        closing=closing,
        emoji=emoji,
        avoid=tuple(phrase.lower() for phrase in strings("avoid", "the phrases to avoid", False)),
        voice=folder / voice,
        rules=tuple(rules),
    )


@cache
def project() -> Texts:
    """The text part of the brand pack of the project, read once per process."""
    return load(config().brand)
