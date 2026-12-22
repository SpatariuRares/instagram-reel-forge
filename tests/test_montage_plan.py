"""The Scene Plan of a montage (plans.of): the assembled footage under the whole reel, the cut
voice as its Voiceover, the opener and the inserts over it and the caption groups, all on the cut
timeline; renderer-neutral, with the cover at `cover_at` and the montage's level."""

import dataclasses
import json
import unittest

from reelforge import compose, handoff, plans
from reelforge.rules import cover_ms

from .test_montage import VOICE_SECONDS, Post


def planned(post: Post) -> plans.PostPlans:
    composed = post.composed()
    return plans.of("clip", composed, post.content, [plans.REEL], out=post.out)


class MontagePlanTest(unittest.TestCase):
    def test_the_footage_runs_under_the_whole_reel_with_the_voice(self) -> None:
        post = Post(self)
        reel = planned(post).reel
        self.assertEqual(reel.scenes, ())
        self.assertEqual(reel.cuts, ())
        self.assertIsNone(reel.music)
        self.assertEqual(reel.seconds, VOICE_SECONDS)
        self.assertEqual(
            reel.footage,
            compose.FootageTrack(str(post.assembled.absolute()), VOICE_SECONDS, audio=False),
        )
        voice = post.folder / "voices/voice.wav"
        self.assertEqual((reel.voiceover.src, reel.voiceover.seconds), (str(voice), 4.0))
        self.assertEqual(reel.loudness, -14.0)
        self.assertEqual(reel.cover, 1.3)

    def test_the_opener_and_the_inserts_are_overlays_at_their_words(self) -> None:
        reel = planned(Post(self)).reel
        self.assertEqual(
            [(o.kind, o.start, o.seconds) for o in reel.overlays],
            [("opener", 0, 1.2), ("panel", 2.6, 0.3), ("card", 2.95, 0.5)],
        )
        self.assertEqual(len(reel.overlays[0].fields["levels"]), 32)
        zoom = {"x": 0.4, "y": 0.2, "scale": 1.45}
        self.assertEqual(
            reel.overlays[1].fields, {"image": "lancio.png", "zoom": zoom, "site": "anthropic.com"}
        )
        self.assertEqual(reel.overlays[2].fields, {"image": "grafica.png"})

    def test_the_captions_group_the_words(self) -> None:
        reel = planned(Post(self)).reel
        self.assertEqual(
            [" ".join(w.text for w in group.words) for group in reel.captions],
            ["Oh,", "senti qua:", "Claude 5.6 è", "uscito,", "e Claude dice", "basta."],
        )
        self.assertEqual(reel.captions[-1].end, VOICE_SECONDS)

    def test_timings_json_comes_from_words_json(self) -> None:
        post = Post(self)
        spoken = planned(post).voiceover
        self.assertEqual(spoken.starts, (0.0,))
        timings = json.loads((post.folder / "voices/timings.json").read_text())
        self.assertEqual(len(timings), 1)
        self.assertEqual(timings[0]["words"][3], {"word": "Claude", "start": 1.2, "end": 1.5})

    def test_the_insert_images_are_the_sources_to_stage(self) -> None:
        post = Post(self)
        reel = planned(post).reel
        self.assertEqual(
            reel.sources.illustrations,
            (
                (post.folder / "shots/lancio.png").absolute(),
                (post.folder / "grafica.png").absolute(),
            ),
        )

    def test_without_the_assembled_footage_the_render_says_to_assemble_it(self) -> None:
        post = Post(self)
        post.assembled.unlink()
        with self.assertRaises(SystemExit) as end:
            planned(post)
        self.assertEqual(
            str(end.exception.code),
            f"clip: {post.assembled} is missing: run `reelforge montage assemble clip` first",
        )

    def test_the_cover_of_the_handoff_is_at_cover_at(self) -> None:
        post = Post(self)
        reel = planned(post).reel
        target = post.out / "clip"
        (target / "reel.mp4").write_bytes(b"mp4")
        built = handoff.build("clip", post.composed(), post.content, target, reel=reel)
        self.assertEqual(built["reel"]["cover_ms"], 1300)
        self.assertEqual(cover_ms(1.3 + 0.25 + 0.05), 1300)


class NeutralMontageTest(unittest.TestCase):
    """The new parts of the reel Scene Plan carry no HyperFrames: no track, no element id."""

    def test_footage_overlays_and_captions_are_plain_data(self) -> None:
        for kind in (compose.FootageTrack, compose.Overlay, compose.CaptionGroup, compose.Word):
            names = {field.name for field in dataclasses.fields(kind)}
            with self.subTest(kind=kind.__name__):
                self.assertEqual(names & {"track", "track_index", "hf_id"}, set())

    def test_an_existing_plan_is_unchanged_by_the_new_fields(self) -> None:
        plan = compose.ReelPlan((), (), None, None, 1.0)
        self.assertEqual(
            (plan.footage, plan.overlays, plan.captions, plan.cover), (None, (), (), None)
        )


if __name__ == "__main__":
    unittest.main()
