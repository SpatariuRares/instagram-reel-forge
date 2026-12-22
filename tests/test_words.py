"""The spoken words of a montage (words.py): words.json on the cut timeline, the word refs of
copy.json, the caption groups and the timings.json of the Voiceover."""

import json
import tempfile
import unittest
from pathlib import Path

from reelforge import words
from reelforge.words import Word, WordsError


def said(*spoken: tuple[str, float, float]) -> list[Word]:
    return [Word(text, start, end) for text, start, end in spoken]


class LoadTest(unittest.TestCase):
    def load(self, data: object) -> list[Word]:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            if data is not None:
                text = data if isinstance(data, str) else json.dumps(data)
                (folder / "words.json").write_text(text)
            return words.load(folder)

    def stop(self, data: object) -> str:
        with self.assertRaises(WordsError) as error:
            self.load(data)
        return str(error.exception)

    def test_words_json_gives_the_words_in_order(self) -> None:
        found = self.load(
            [{"word": "Ciao", "start": 0.1, "end": 0.4}, {"word": "a", "start": 0.5, "end": 0.6}]
        )
        self.assertEqual(found, said(("Ciao", 0.1, 0.4), ("a", 0.5, 0.6)))

    def test_a_missing_or_malformed_words_json_stops_naming_the_problem(self) -> None:
        self.assertIn("words.json is missing", self.stop(None))
        self.assertIn("not JSON", self.stop("{"))
        self.assertIn("not a list of words", self.stop({"word": "x"}))
        self.assertIn("word 2 has no text", self.stop([{"word": "a", "start": 0, "end": 1}, {}]))
        self.assertIn(
            "word 1 (a) without start and end in seconds",
            self.stop([{"word": "a", "start": "0", "end": 1}]),
        )
        self.assertIn(
            "word 2 (b) starts at 0.5, before word 1",
            self.stop(
                [{"word": "a", "start": 1, "end": 1.2}, {"word": "b", "start": 0.5, "end": 0.6}]
            ),
        )


class RefTest(unittest.TestCase):
    WORDS = said(("Oh,", 0, 0.2), ("Claude", 0.3, 0.6), ("claude.", 1.0, 1.4), ("12%", 2, 2.4))

    def test_a_ref_is_the_first_occurrence_case_and_punctuation_aside(self) -> None:
        self.assertEqual(words.ref(self.WORDS, "claude"), self.WORDS[1])
        self.assertEqual(words.ref(self.WORDS, "OH"), self.WORDS[0])
        self.assertEqual(words.ref(self.WORDS, "12%"), self.WORDS[3])

    def test_a_ref_with_a_number_is_the_nth_occurrence(self) -> None:
        self.assertEqual(words.ref(self.WORDS, "Claude#2"), self.WORDS[2])

    def test_a_ref_that_matches_no_word_stops(self) -> None:
        for name, times in (("Claude#3", "2 times"), ("Fable", "0 times")):
            with self.subTest(name=name), self.assertRaises(WordsError) as error:
                words.ref(self.WORDS, name)
            self.assertEqual(
                str(error.exception),
                f"the word ref «{name}» matches no word of words.json ({times})",
            )


class GroupsTest(unittest.TestCase):
    def texts(self, spoken: list[Word]) -> list[str]:
        return [" ".join(w.text for w in g.words) for g in words.groups(spoken)]

    def test_up_to_three_words(self) -> None:
        spoken = said(*((w, n * 0.3, n * 0.3 + 0.2) for n, w in enumerate("a b c d e".split())))
        self.assertEqual(self.texts(spoken), ["a b c", "d e"])

    def test_up_to_fifteen_characters(self) -> None:
        spoken = said(("costituzione", 0, 0.5), ("nuova", 0.6, 0.8), ("sì", 0.9, 1))
        self.assertEqual(self.texts(spoken), ["costituzione", "nuova sì"])

    def test_a_group_closes_after_punctuation_and_before_a_long_silence(self) -> None:
        spoken = said(("Oh,", 0, 0.2), ("senti", 0.3, 0.5), ("qua", 1.3, 1.5), ("ok", 1.6, 1.8))
        self.assertEqual(self.texts(spoken), ["Oh,", "senti", "qua ok"])

    def test_a_group_shows_until_the_next_one_and_the_last_until_the_end(self) -> None:
        spoken = said(("Oh,", 0.1, 0.3), ("senti", 0.5, 0.8), ("qua", 3.0, 3.2))
        found = words.groups(spoken, seconds=5.0)
        self.assertEqual(
            [(g.start, g.end) for g in found], [(0.06, 0.46), (0.46, 1.4), (2.96, 5.0)]
        )


class TimingsTest(unittest.TestCase):
    def test_timings_json_is_one_block_with_the_words(self) -> None:
        self.assertEqual(
            words.timings(said(("Ciao", 0.1, 0.4), ("a", 0.5, 0.6))),
            [
                {
                    "start": 0,
                    "end": 0.6,
                    "words": [
                        {"word": "Ciao", "start": 0.1, "end": 0.4},
                        {"word": "a", "start": 0.5, "end": 0.6},
                    ],
                }
            ],
        )


if __name__ == "__main__":
    unittest.main()
