"""The montage model (models/montage.py): a reel cut from the author's own footage, with inserts
anchored to the spoken words, an opener and word-by-word captions. Its copy.json fields and the
rules `reelforge check` stops on, through content.composed and models.model_of."""

import json
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from reelforge import content, models, montage_media

FACT = "https://www.anthropic.com/news/claude-5-6"
FACTS = {"research": [{"url": FACT, "fact": "Claude 5.6 is out"}]}
# The spoken words on the cut timeline: «Oh, senti qua: Claude 5.6 è uscito, e Claude dice
# basta.» about 4 seconds.
WORDS = [
    ("Oh,", 0.10, 0.30),
    ("senti", 0.40, 0.70),
    ("qua:", 0.75, 1.00),
    ("Claude", 1.20, 1.50),
    ("5.6", 1.55, 1.90),
    ("è", 1.95, 2.00),
    ("uscito,", 2.05, 2.40),
    ("e", 2.50, 2.55),
    ("Claude", 2.60, 2.90),
    ("dice", 2.95, 3.20),
    ("basta.", 3.25, 3.70),
]
VOICE_SECONDS = 4.0


def montage(**fields: object) -> dict:
    """The copy.json of a montage, with `fields` in place of the default ones (None removes)."""
    copy = {
        "format": "montage",
        "formats": ["reel"],
        "name": "Claude 5.6",
        "footage": "FOOTAGE",
        "caption": "Claude 5.6 è uscito.\n\nLe fonti nel primo commento.",
        "cover_at": 1.3,
        "opener": {"until": "Claude"},
        "inserts": [
            {
                "at": "Claude#2",
                "seconds": 0.3,
                "image": "shots/lancio.png",
                "kind": "panel",
                "zoom": {"x": 0.4, "y": 0.2, "scale": 1.45},
                "source": FACT,
            },
            {"at": "dice", "seconds": 0.5, "image": "grafica.png", "kind": "card"},
        ],
    }
    copy |= fields
    return {key: value for key, value in copy.items() if value is not None}


def silent_wav(path: Path, seconds: float, rate: int = 8000) -> None:
    """A WAV of `seconds`, a faint tone, so the opener has levels to read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        frames = int(seconds * rate)
        samples = (int(3000 * math.sin(n / 7) * (n / frames)) for n in range(frames))
        audio.writeframes(b"".join(struct.pack("<h", s) for s in samples))


class Post:
    """A temporary project folder with a montage post `clip` in content/, its footage in
    media/clip/ outside it, and its renders folder: copy.json (FOOTAGE becomes the footage
    folder), facts.json, cuts.json, words.json, the insert images, the cut voice and the
    assembled footage."""

    def __init__(self, case: unittest.TestCase, copy: dict | None = None) -> None:
        tmp = tempfile.TemporaryDirectory()
        case.addCleanup(tmp.cleanup)
        # The clips are not real videos: each lasts 6 seconds for the check of the cuts.
        case.enterContext(mock.patch.object(montage_media, "clip_seconds", lambda clip: 6.0))
        self.root = Path(tmp.name)
        self.content = self.root / "content"
        self.folder = self.content / "clip"
        self.out = self.root / "renders"
        self.footage = self.root / "media/clip"
        self.footage.mkdir(parents=True)
        (self.footage / "take.mov").write_bytes(b"mov")
        self.folder.mkdir(parents=True)
        self.write_copy(montage() if copy is None else copy)
        self.write("facts.json", FACTS)
        self.write("cuts.json", [{"clip": "take.mov", "in": 1.0, "out": 5.0}])
        self.write("words.json", [{"word": w, "start": s, "end": e} for w, s, e in WORDS])
        (self.folder / "shots").mkdir()
        (self.folder / "shots/lancio.png").write_bytes(b"\x89PNG")
        (self.folder / "grafica.png").write_bytes(b"\x89PNG")
        silent_wav(self.folder / "voices/voice.wav", VOICE_SECONDS)
        self.assembled = self.out / "clip/montage/footage.mp4"
        self.assembled.parent.mkdir(parents=True)
        self.assembled.write_bytes(b"mp4")

    def write_copy(self, copy: dict) -> None:
        if copy.get("footage") == "FOOTAGE":
            copy = copy | {"footage": str(self.footage)}
        self.write("copy.json", copy)

    def write(self, name: str, data: object) -> None:
        (self.folder / name).write_text(json.dumps(data, ensure_ascii=False))

    def composed(self) -> dict:
        return content.composed("clip", self.content)


class MontageModelTest(unittest.TestCase):
    def stop(self, post: Post) -> str:
        with self.assertRaises(SystemExit) as end:
            post.composed()
        return str(end.exception.code)

    def test_format_montage_picks_the_engine_model(self) -> None:
        self.assertIn("montage", models.ENGINE)
        post = Post(self).composed()
        self.assertEqual(models.model_of(post).name, "montage")
        self.assertEqual(models.model_of(post).reel(post), [])

    def test_the_composed_post_has_the_word_times_of_its_opener_and_inserts(self) -> None:
        post = Post(self).composed()
        self.assertEqual(post["opener"]["end"], 1.2)
        self.assertEqual([i["start"] for i in post["inserts"]], [2.6, 2.95])
        self.assertEqual(post["cover_at"], 1.3)
        self.assertEqual(
            [Path(image).name for image in post["images"]], ["lancio.png", "grafica.png"]
        )

    def test_a_montage_makes_only_a_reel(self) -> None:
        for formats in (["reel", "carousel"], None):
            with self.subTest(formats=formats):
                post = Post(self, montage(formats=formats))
                if formats is None:
                    # Without `formats`, the project's page formats, with a carousel.
                    self.assertIn("a montage makes only a reel", self.stop(post))
                else:
                    self.assertIn('write "formats": ["reel"]', self.stop(post))

    def test_missing_or_malformed_cuts_or_words_stop(self) -> None:
        post = Post(self)
        (post.folder / "cuts.json").unlink()
        self.assertIn("cuts.json is missing", self.stop(post))
        post = Post(self)
        post.write("cuts.json", [{"clip": "take.mov", "in": "1"}])
        self.assertIn("cut 1: `in` is a number of seconds", self.stop(post))
        post = Post(self)
        (post.folder / "words.json").unlink()
        self.assertIn("words.json is missing", self.stop(post))
        post = Post(self)
        post.write("words.json", [{"word": "a"}])
        self.assertIn("word 1 (a) without start and end", self.stop(post))

    def test_a_word_ref_that_matches_no_word_stops(self) -> None:
        inserts = montage()["inserts"]
        inserts[1] = inserts[1] | {"at": "Fable"}
        post = Post(self, montage(opener={"until": "Claude#3"}, inserts=inserts))
        message = self.stop(post)
        self.assertIn("opener: the word ref «Claude#3» matches no word of words.json", message)
        self.assertIn("insert 2: the word ref «Fable» matches no word of words.json", message)

    def test_a_cut_outside_its_clip_stops(self) -> None:
        post = Post(self)
        post.write(
            "cuts.json",
            [
                {"clip": "other.mov", "in": 0, "out": 1},
                {"clip": "take.mov", "in": 2, "out": 2},
                {"clip": "take.mov", "in": 1, "out": 9},
            ],
        )
        message = self.stop(post)
        self.assertIn("cut 1 (other.mov): other.mov is not in", message)
        self.assertIn("cut 2 (take.mov): in 2.0 is not before out 2.0", message)
        self.assertIn("cut 3 (take.mov): out 9.0 is past the end of the clip", message)

    def test_an_insert_image_that_is_missing_stops(self) -> None:
        post = Post(self)
        (post.folder / "grafica.png").unlink()
        self.assertIn("insert 2: grafica.png is not in", self.stop(post))

    def test_an_insert_overlapping_another_stops(self) -> None:
        inserts = montage()["inserts"]
        inserts[0] = inserts[0] | {"seconds": 1.0}
        self.assertIn(
            "insert 2 (at «dice», 2.95 s) starts before insert 1 ends (3.6 s)",
            self.stop(Post(self, montage(inserts=inserts))),
        )

    def test_an_insert_source_that_is_not_a_fact_url_stops(self) -> None:
        inserts = montage()["inserts"]
        inserts[1] = inserts[1] | {"source": "https://elsewhere.example/"}
        self.assertIn(
            "insert 2: the source https://elsewhere.example/ is not a fact url in facts.json",
            self.stop(Post(self, montage(inserts=inserts))),
        )

    def test_the_fields_of_an_insert_are_checked(self) -> None:
        inserts = [
            {"at": "dice", "seconds": 0, "image": "grafica.png", "kind": "popup"},
            {"at": "basta", "seconds": 0.2, "image": "../out.png", "kind": "card"},
            {
                "at": "senti",
                "seconds": 0.2,
                "image": "grafica.png",
                "kind": "card",
                "zoom": {"x": 2, "y": 0.5, "scale": 0.5},
            },
        ]
        message = self.stop(Post(self, montage(inserts=inserts)))
        self.assertIn("insert 1: «seconds» is a number of seconds above 0", message)
        self.assertIn("insert 1: «kind» is panel or card", message)
        self.assertIn("insert 2: «image» is a file of the post folder", message)
        self.assertIn("insert 3: «zoom» is {x, y from 0 to 1, scale from 1}", message)

    def test_the_caption_follows_the_rules_of_every_model(self) -> None:
        self.assertIn("the caption is empty", self.stop(Post(self, montage(caption=" "))))

    def test_missing_fields_stop(self) -> None:
        self.assertEqual(
            self.stop(Post(self, montage(footage=None, caption=None))),
            "copy.json of clip without footage, caption",
        )

    def test_cover_at_is_seconds_of_the_cut_timeline(self) -> None:
        self.assertIn(
            "«cover_at» is a number of seconds of the cut timeline",
            self.stop(Post(self, montage(cover_at="1"))),
        )
        self.assertEqual(Post(self, montage(cover_at=None)).composed()["cover_at"], 0)

    def test_the_first_scene_puts_the_cover_at_cover_at(self) -> None:
        from reelforge.rules import cover_ms

        self.assertEqual(cover_ms(content.first_scene(montage(cover_at=1.3))), 1300)


if __name__ == "__main__":
    unittest.main()
