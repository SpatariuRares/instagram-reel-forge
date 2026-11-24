"""The content language of the posts: `page.language` in reelforge.toml, a code from
LANGUAGES. The engine itself speaks English (code, documentation, command line and messages);
the posts speak the project's language.

The fixed texts the engine writes into a post come from here, one table per language: the swipe
hint of the covers, the label before a source, the default tags of the blocks, the labels of the
composition variables and the `lang` attribute of the pages. A block fragment (engine or brand
pack) asks for one with a `{{text:<key>}}` placeholder, which `localized` replaces with the text
of the project's language before the block is filled.

Adding a language is adding a table with the same keys as the others (tests/test_language.py
checks that they match). Everything else the engine checks (word counts, reading time, figures,
sources, phrases to avoid from the brand pack) does not depend on the language.
"""

import re

# One table per language, by code (ISO 639-1). Every table has the same keys.
LANGUAGES = {
    "it": {
        "lang": "it",
        "swipe": "Scorri →",
        "source": "Fonte:",
        "tag_hook": "Da sapere",
        "tag_who": "Chi è",
        "tag_fact": "Lo sapevi?",
        "tag_list": "In breve",
        "tag_figure": "In numeri",
        "label_name": "Nome della startup",
        "label_what": "Cosa fa",
        "label_what_key": "Il fatto forte, parole di cosa fa (facoltativo)",
        "label_sector_emoji": "Emoji del settore",
        "label_tag_who": "Etichetta di chi è",
        "label_hook_text": "Aggancio, senza emoji",
        "label_topic_emoji": "Emoji del tema",
        "label_tag_hook": "Etichetta del gancio",
    },
    "en": {
        "lang": "en",
        "swipe": "Swipe →",
        "source": "Source:",
        "tag_hook": "Good to know",
        "tag_who": "Who they are",
        "tag_fact": "Did you know?",
        "tag_list": "In short",
        "tag_figure": "By the numbers",
        "label_name": "Startup name",
        "label_what": "What it does",
        "label_what_key": "The key fact, words from what it does (optional)",
        "label_sector_emoji": "Sector emoji",
        "label_tag_who": "Who-they-are tag",
        "label_hook_text": "Hook, without emoji",
        "label_topic_emoji": "Topic emoji",
        "label_tag_hook": "Hook tag",
    },
}
# A fixed text in a fragment or in a variable of a block: `{{text:swipe}}`.
PLACEHOLDER = re.compile(r"\{\{text:(\w+)\}\}")


def code() -> str:
    """The content language of the project, `page.language` of reelforge.toml."""
    # config.py validates the language against LANGUAGES: imported here, not at the top.
    from .config import project

    return project().language


def text(key: str) -> str:
    """A fixed text of the engine in the project's language."""
    return LANGUAGES[code()][key]


def localized(source: str) -> str:
    """`source` with every `{{text:<key>}}` replaced by that text in the project's language; an
    unknown key stops with KeyError, naming it."""
    if "{{text:" not in source:
        return source
    table = LANGUAGES[code()]

    def replaced(found: re.Match) -> str:
        if found[1] not in table:
            raise KeyError(f"{{{{text:{found[1]}}}}}: not a text of reelforge/language.py")
        return table[found[1]]

    return PLACEHOLDER.sub(replaced, source)
