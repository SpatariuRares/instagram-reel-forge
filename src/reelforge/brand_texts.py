"""La parte testuale del brand pack (#405): la tabella `[texts]` di brand.toml, nella cartella del
brand pack dichiarata in reelforge.toml (`folders.brand`). Il motore non ha testi suoi: hashtag,
chiusura della didascalia, emoji, frasi da evitare e voce vengono tutti da qui. Le altre tabelle
del file (marchio, stile, presentatrice) le leggono altri moduli.

    [texts]
    hashtags = ["#uno", "#due"]       # fissi, in fondo a ogni didascalia composta dal motore
    closing = "Seguici!"              # la riga prima degli hashtag
    emoji = true                      # false: nessuna emoji nelle didascalie
    avoid = ["frase superata"]        # frasi che non escono mai, senza badare alle maiuscole
    voice = "voce.md"                 # voce e tono, relativo al brand pack, letto dalle skill
    rules = ["pacchetto.modulo"]      # facoltativo: le regole in più del brand pack

Il punto di estensione è `rules`: moduli Python importabili dal progetto (la cartella di build.py
è nel percorso), ognuno con una o tutte e due queste funzioni, chiamate in ordine:

    def hashtags(facts: dict, hashtags: list[str]) -> list[str]
        # gli hashtag del post, dati i suoi fatti (facts.json) e quelli fin qui
    def caption_problems(caption: str, facts: dict) -> list[str]
        # perché la didascalia del post non esce, oltre ai limiti di Instagram

Si ferma con `BrandError` se il file, un campo o un modulo delle regole manca: mai un valore
indovinato."""

import importlib
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import ModuleType

from .config import project as config
from .texts import HASHTAG

FILE = "brand.toml"
# Le funzioni che un modulo delle regole può avere: ne serve almeno una.
HOOKS = ("hashtags", "caption_problems")


class BrandError(Exception):
    """Il brand pack manca, non si legge o gli manca un campo: il messaggio dice quale."""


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
        """Gli hashtag di un post: quelli fissi, passati alle regole del brand pack."""
        tags = list(self.hashtags)
        for rule in self._hooks("hashtags"):
            tags = rule(facts, tags)
        return tags

    def caption_problems(self, caption: str, facts: dict) -> list[str]:
        """I problemi della didascalia che dicono le regole del brand pack."""
        return [
            problem for rule in self._hooks("caption_problems") for problem in rule(caption, facts)
        ]


def load(folder: Path) -> Texts:
    """La parte testuale del brand pack in `folder`."""
    file = folder / FILE
    try:
        data = tomllib.loads(file.read_text())
    except FileNotFoundError as error:
        raise BrandError(f"manca {file}: il brand pack dichiara lì i suoi testi") from error
    except tomllib.TOMLDecodeError as error:
        raise BrandError(f"{file}: non è TOML valido ({error})") from error
    texts = data.get("texts")
    texts = texts if isinstance(texts, dict) else {}

    def fail(key: str, meaning: str) -> BrandError:
        return BrandError(f"{file}: texts.{key} è {meaning}")

    def strings(key: str, meaning: str, required: bool = True) -> tuple[str, ...]:
        value = texts.get(key, None if required else [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise fail(key, f"{meaning}, un elenco di stringhe non vuote")
        return tuple(value)

    hashtags = strings("hashtags", "gli hashtag fissi")
    if not hashtags or any(not HASHTAG.fullmatch(tag) for tag in hashtags):
        raise fail("hashtags", "gli hashtag fissi, almeno uno e ognuno come «#parola»")
    closing = texts.get("closing")
    if not isinstance(closing, str) or not closing.strip():
        raise fail("closing", "la chiusura della didascalia, una stringa non vuota")
    emoji = texts.get("emoji")
    if not isinstance(emoji, bool):
        raise fail("emoji", "se le didascalie hanno emoji, true o false")
    voice = texts.get("voice")
    if not isinstance(voice, str) or not (folder / voice).is_file():
        raise fail("voice", f"il file della voce e del tono, che c'è in {folder}")
    rules = []
    for name in strings("rules", "i moduli delle regole in più", required=False):
        try:
            module = importlib.import_module(name)
        except ImportError as error:
            raise fail("rules", f"«{name}», un modulo che non si importa ({error})") from error
        if not any(hasattr(module, hook) for hook in HOOKS):
            raise fail("rules", f"«{name}», un modulo senza {' né '.join(HOOKS)}")
        rules.append(module)
    return Texts(
        hashtags=hashtags,
        closing=closing,
        emoji=emoji,
        avoid=tuple(phrase.lower() for phrase in strings("avoid", "le frasi da evitare", False)),
        voice=folder / voice,
        rules=tuple(rules),
    )


@cache
def project() -> Texts:
    """La parte testuale del brand pack del progetto, letta una volta per processo."""
    return load(config().brand)
