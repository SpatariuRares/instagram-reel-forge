"""The public API of the engine: the only door through which the project (its code, its
brand pack, its publishing and its command line) enters the engine. The rest of the package is
internal and may change; tests/test_engine.py checks that the engine does not depend on a project,
and the project enforces the boundary on its side. Importing it reads nothing: the configuration
is read on first use.

Configuration and folders
    project()            the configuration of reelforge.toml (folders, states, language, post
                         types, the Page Type Preset), read once per process; ConfigError if
                         missing or wrong
    language()           the content language of the posts, a code (`page.language`)
    post_folder(name[, content])  the folder of a post, inside the folder of its state
    post_folders([content])       the folders of all the posts, of every state
    slug(text)           the text as a folder or file name

The post
    composed(name[, content[, copy]])  copy.json completed by its model with the facts, with the
                         caption; stops with the reason if the rules do not hold
    first_scene(copy)    how long the first scene of the reel lasts, in seconds
    cover_ms(seconds)    the moment of the reel cover, in milliseconds
    EXPLAINER            the `format` of the copy.json of an explainer
    MAX_SLIDES           the most slides of a carousel (the Instagram limit)

The states and the content repo
    approve, mark_published  move a post to the next state, with commit and push
                         (StateError if the state is not the right one)
    commit_and_push(repo, files, message[, git])  saves the changed files of the content repo;
                         GIT is the version control command

The render (promotional reels), by the Renderer of the project (`providers.renderer`;
HyperFrames is the default Renderer)
    base(project)        tokens, fonts, brand and sounds of the brand pack in a Renderer project
    check_render(project, label)       the Renderer's check: stops if the project does not
                         render cleanly
    render_reel(project, mp4, label)   the reel as MP4, with the loudness and motion checks

The brand pack
    brand_pack()         the brand pack of the project, with the presenter
    brand_texts()        its texts (BrandTexts): hashtags, closing, emoji, extra rules
    knowledge()          the project files the skills read ([knowledge]), by key, as paths

The blocks and the models of the brand pack (the same contract as the engine ones)
    Block, Check, Fill, Sound, variable, standard_fill, CATALOG, Model
    caption_problems, slide_themes, by_source, hook_text, hook_size, reading_scene

The command line (cli.py), which the project extends with its own commands
    ready()              reads configuration and brand pack, or stops the command with a line
    options(argv)        the arguments and the folders (--example, --content=, --out=)
    run(args, content, renders)  an engine command; False if it is not one
    checked(name, content)       `check`: the rules of the post and [checks] (exit 3 if extra
                                 checks could not run); returns the line to print

Deprecated names: they still work, with a DeprecationWarning that names the replacement, and go
away in 0.4.0
    check_hyperframes    now check_render
"""

import warnings

from reelforge.blocks import CATALOG, Block, Check, Fill, Sound, standard_fill, variable

from . import brand as _brand
from . import brand_texts as _brand_texts
from . import language as _language
from .assets import base, hook_size
from .brand import Brand
from .brand_texts import Texts as BrandTexts
from .cli import checked, options, ready, run
from .config import ConfigError, project
from .content import composed, first_scene
from .info import knowledge
from .models import EXPLAINER, Model
from .paths import post_folder, post_folders, slug
from .render import check as check_render
from .render import render_reel
from .repository import GIT, commit_and_push
from .rules import MAX_SLIDES, caption_problems, cover_ms, slide_themes
from .states import StateError, approve, mark_published
from .texts import by_source, hook_text, reading_scene


def brand_pack() -> Brand:
    """The brand pack of the project, read once per process."""
    return _brand.current()


def brand_texts() -> BrandTexts:
    """The texts of the brand pack of the project."""
    return _brand_texts.project()


def language() -> str:
    """The content language of the posts, `page.language` of reelforge.toml: brand pack rules
    that only make sense in one language (accents, spelling) can check it."""
    return _language.code()


# The old names of the API, each with its replacement: they stay for one minor version.
_DEPRECATED = {"check_hyperframes": "check_render"}
_REMOVED_IN = "0.4.0"


def __getattr__(name: str) -> object:
    """An old name of the API: its replacement, with a DeprecationWarning that names it."""
    if name not in _DEPRECATED:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    replacement = _DEPRECATED[name]
    warnings.warn(
        f"reelforge.api.{name} is deprecated and will be removed in {_REMOVED_IN}: "
        f"use reelforge.api.{replacement}",
        DeprecationWarning,
        stacklevel=2,
    )
    return globals()[replacement]


__all__ = [
    "CATALOG",
    "EXPLAINER",
    "GIT",
    "MAX_SLIDES",
    "Block",
    "BrandTexts",
    "Check",
    "ConfigError",
    "Fill",
    "Model",
    "Sound",
    "StateError",
    "approve",
    "base",
    "brand_pack",
    "brand_texts",
    "by_source",
    "caption_problems",
    # Deprecated (_DEPRECATED): listed so that `import *` still gets it, with its warning.
    "check_hyperframes",  # noqa: F822 (from __getattr__)
    "check_render",
    "checked",
    "commit_and_push",
    "composed",
    "cover_ms",
    "first_scene",
    "hook_size",
    "hook_text",
    "knowledge",
    "language",
    "mark_published",
    "options",
    "post_folder",
    "post_folders",
    "project",
    "reading_scene",
    "ready",
    "render_reel",
    "run",
    "slide_themes",
    "slug",
    "standard_fill",
    "variable",
]
