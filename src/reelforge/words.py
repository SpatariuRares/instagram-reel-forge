"""The spoken words of a montage, on the cut timeline: `<post>/words.json`, a list of
`{"word", "start", "end"}` in seconds, in order. The skill writes it with its Transcription
Provider and the author corrects it; the Engine never transcribes. From it come the word refs of
copy.json (`"<word>"`, its first occurrence, or `"<word>#<n>"`, the n-th), the caption groups
of the reel and the timings.json of the Voiceover (one block, with its words)."""

import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path

FILE = "words.json"
# A caption group: at most this many words or characters (spaces included; a longer single word
# stays alone), and it closes after a word that ends with punctuation or before a silence longer
# than GAP seconds.
GROUP_WORDS = 3
GROUP_CHARS = 15
GAP = 0.7
# A group shows from a moment before its first word until the next group, at most this long
# after its last word.
LEAD = 0.04
HOLD = 0.6


class WordsError(ValueError):
    """words.json missing or malformed, or a word ref that matches no word: one line."""


@dataclass(frozen=True)
class Word:
    """A spoken word and when it starts and ends, in seconds of the cut timeline."""

    text: str
    start: float
    end: float


@dataclass(frozen=True)
class CaptionGroup:
    """The words shown together in a caption, from `start` to `end` (seconds of the reel)."""

    start: float
    end: float
    words: tuple[Word, ...]


def load(post_folder: Path) -> list[Word]:
    """The words of words.json in `post_folder`; WordsError if it is missing, not JSON, not a
    list of words with a text and their start and end in seconds, or not in order."""
    path = post_folder / FILE
    if not path.is_file():
        raise WordsError(f"{path} is missing: the words of the cut timeline, from the skill")
    try:
        found = json.loads(path.read_text())
    except ValueError as error:
        raise WordsError(f"{path}: not JSON ({error})") from None
    if not isinstance(found, list) or not found:
        raise WordsError(f'{path}: not a list of words [{{"word", "start", "end"}}]')
    words = []
    for n, item in enumerate(found, start=1):
        text = item.get("word") if isinstance(item, dict) else None
        start = item.get("start") if isinstance(item, dict) else None
        end = item.get("end") if isinstance(item, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise WordsError(f"{path}: word {n} has no text («word»)")
        if not all(_seconds(value) for value in (start, end)):
            raise WordsError(f"{path}: word {n} ({text}) without start and end in seconds")
        if end < start:
            raise WordsError(f"{path}: word {n} ({text}) ends before it starts")
        if words and start < words[-1].start:
            raise WordsError(
                f"{path}: word {n} ({text}) starts at {start:g}, before word {n - 1}: "
                "the words go in order"
            )
        words.append(Word(text.strip(), float(start), float(end)))
    return words


def _seconds(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and value >= 0


def bare(text: str) -> str:
    """A word as a ref matches it: lower case, without the punctuation around it."""
    start, end = 0, len(text)
    while start < end and unicodedata.category(text[start]).startswith("P"):
        start += 1
    while end > start and unicodedata.category(text[end - 1]).startswith("P"):
        end -= 1
    return text[start:end].lower()


def ref(words: list[Word], name: str) -> Word:
    """The word a ref names: `"<word>"`, its first occurrence, or `"<word>#<n>"`, the n-th
    (from 1), matched case-insensitively without punctuation; WordsError if none."""
    text, mark, count = str(name).rpartition("#")
    if not mark or not count.isdigit() or int(count) < 1:
        text, count = str(name), "1"
    wanted, n = bare(text), int(count)
    found = [word for word in words if bare(word.text) == wanted]
    if not wanted or len(found) < n:
        times = f"{len(found)} time{'s' if len(found) != 1 else ''}"
        raise WordsError(f"the word ref «{name}» matches no word of words.json ({times})")
    return found[n - 1]


def groups(words: list[Word], seconds: float | None = None) -> list[CaptionGroup]:
    """The caption groups of `words`: up to GROUP_WORDS words or GROUP_CHARS characters, closing
    after punctuation or before a silence over GAP. Each shows LEAD before its first word until
    the next group, at most HOLD after its last word; the last until `seconds`, the end of the
    reel, if given."""
    grouped, current = [], []
    for n, word in enumerate(words):
        text = " ".join(w.text for w in [*current, word])
        if current and len(text) > GROUP_CHARS:
            grouped.append(current)
            current = []
        current.append(word)
        following = words[n + 1] if n + 1 < len(words) else None
        punctuated = unicodedata.category(word.text[-1]).startswith("P")
        silent = following is not None and following.start - word.end > GAP
        if len(current) >= GROUP_WORDS or punctuated or silent:
            grouped.append(current)
            current = []
    if current:
        grouped.append(current)
    found = []
    for n, group in enumerate(grouped):
        start = max(0.0, round(group[0].start - LEAD, 2))
        end = round(group[-1].end + HOLD, 2)
        if n + 1 < len(grouped):
            end = min(end, round(grouped[n + 1][0].start - LEAD, 2))
        elif seconds is not None:
            end = max(round(seconds, 2), start)
        found.append(CaptionGroup(start, end, tuple(group)))
    return found


def timings(words: list[Word]) -> list[dict]:
    """The timings.json of the Voiceover of a montage: one block from the start, with its
    words."""
    spoken = [{"word": w.text, "start": w.start, "end": w.end} for w in words]
    return [{"start": 0, "end": words[-1].end if words else 0, "words": spoken}]
