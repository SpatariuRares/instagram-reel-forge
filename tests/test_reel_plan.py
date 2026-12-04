"""The Scene Plan of the reel, as data: the scenes in order with their start and length, the cuts,
the music, the Voiceover and the total. No HTML: the plan is what the Renderer receives."""

import dataclasses
import unittest
from pathlib import Path

from reelforge import compose, models
from reelforge.blocks import CATALOG, Sound
from reelforge.voiceover import Voiceover

from .examples import audio_brand

# An explainer: the cover (3 s), a short point (4 s, the minimum), a long one (9 s, the maximum)
# and the closing block of the test brand pack (3 s).
SHORT = {"tag": "Cos'è", "title": "Un bollino", "text": "Una legge.", "pose": "spiega"}
LONG = {
    "tag": "Regole",
    "title": "Tutte queste",
    "items": [["✅", "Società di capitali piccola o media"]] * 8,
    "pose": "indica",
}
POST = {
    "format": models.EXPLAINER,
    "hook_text": "Equity? Zero panico.",
    "emoji": "📚",
    "slides": [SHORT, LONG],
}
# Three script blocks for the cover and the two points, and voice.wav 9.8 seconds long.
VOICEOVER = Voiceover(Path("voice.wav"), 9.8, (0, 2.5, 6.25))


def plan(voiceover=None) -> compose.ReelPlan:
    return compose.reel_plan(
        POST, models.model_of(POST).reel(POST), voiceover, music="assets/my-music.mp3"
    )


class ReelPlanTest(unittest.TestCase):
    def setUp(self) -> None:
        audio_brand(self)

    def test_each_scene_lasts_as_its_block_says_one_after_the_other(self) -> None:
        reel = plan()
        self.assertEqual(
            [scene.block for scene in reel.scenes], ["cover", "point", "point", "closing"]
        )
        self.assertEqual([scene.start for scene in reel.scenes], [0, 3, 7, 16])
        self.assertEqual([scene.seconds for scene in reel.scenes], [3, 4, 9, 3])
        self.assertEqual(reel.seconds, 19)

    def test_a_voiced_scene_lasts_until_the_next_script_block_the_others_as_their_block(
        self,
    ) -> None:
        reel = plan(VOICEOVER)
        # The cover until the second block, the first point until the third, the second point
        # until the end of the voiceover; the closing keeps its 3 seconds.
        self.assertEqual([scene.start for scene in reel.scenes], [0, 2.5, 6.25, 9.8])
        self.assertEqual([scene.seconds for scene in reel.scenes], [2.5, 3.75, 3.55, 3])
        self.assertEqual(reel.seconds, 12.8)

    def test_the_voiceover_is_a_sound_of_the_plan_from_the_start_at_full_volume(self) -> None:
        # Like the music and the whooshes: its absolute source, its length in hundredths.
        long = Voiceover(Path("/voices/voice.wav"), 9.8049, (0, 2.5, 6.25))
        self.assertEqual(plan(long).voiceover, Sound("voiceover", "/voices/voice.wav", 9.8, 1))
        self.assertIsNone(plan().voiceover)

    def test_a_cut_starts_half_a_wipe_before_each_scene_after_the_first(self) -> None:
        reel = plan()
        self.assertEqual([cut.start for cut in reel.cuts], [2.75, 6.75, 15.75])
        # The wipe colours take turns, from the action one.
        self.assertEqual([cut.colour for cut in reel.cuts], ["action", "accent", "action"])
        # Each with its whoosh, at the start of the wipe.
        self.assertEqual(
            [(cut.whoosh.id, cut.whoosh.at) for cut in reel.cuts],
            [("whoosh-1", 2.75), ("whoosh-2", 6.75), ("whoosh-3", 15.75)],
        )
        whoosh = reel.cuts[0].whoosh
        self.assertEqual(
            (whoosh.src, whoosh.seconds, whoosh.volume), ("/brand/sfx/swish.wav", 0.57, 0.8)
        )
        voiced = plan(VOICEOVER)
        self.assertEqual([cut.start for cut in voiced.cuts], [2.25, 6, 9.55])

    def test_the_music_lasts_as_the_reel_and_plays_lower_under_the_voiceover(self) -> None:
        music = plan().music
        # From the start, alone, fading in and out.
        self.assertEqual(
            (music.src, music.at, music.seconds, music.volume), ("assets/my-music.mp3", 0, 19, 0.8)
        )
        self.assertEqual((music.fade_in, music.fade_out), (0.2, 1.2))
        music = plan(VOICEOVER).music
        self.assertEqual((music.at, music.seconds, music.volume), (0, 12.8, 0.3))

    def test_scoring_a_plan_gives_it_the_music_it_would_have_been_built_with(self) -> None:
        # plans.of builds the reel Scene Plan once, then finds its music for its length.
        for voiceover in (None, VOICEOVER):
            silent = compose.reel_plan(POST, models.model_of(POST).reel(POST), voiceover)
            self.assertEqual(compose.scored(silent, "assets/my-music.mp3"), plan(voiceover))

    def test_the_model_says_whether_the_music_mixes_after_the_whooshes_of_the_cuts(self) -> None:
        # The explainer mixes its music after them; a model that says nothing, before them (the
        # card model of the test brand pack, the default of a post without `format`).
        self.assertIs(plan().music_after_cuts, True)
        card = compose.reel_plan({"name": "Lumen", "what": "Lampade."}, [{"kind": "cover"}])
        self.assertIs(card.music_after_cuts, False)

    def test_the_sounds_of_a_block_play_at_their_offset_from_the_start_of_its_scene(self) -> None:
        reel = plan()
        # The sticker of the cover 2.2 seconds in; the «pop» of the closing of the test brand
        # pack 0.4 seconds after its scene starts, at 16.
        [sticker] = reel.scenes[0].sounds
        self.assertEqual(
            (sticker.id, sticker.src, sticker.at, sticker.seconds, sticker.volume),
            ("sfx-sticker", "/brand/sfx/chime.wav", 2.2, 0.72, 0.7),
        )
        self.assertEqual(reel.scenes[1].sounds, ())
        [pop] = reel.scenes[3].sounds
        self.assertEqual((pop.id, pop.at, pop.seconds, pop.volume), ("sfx-end", 16.4, 0.72, 0.7))

    def test_a_block_can_move_a_sound_from_its_offset_by_the_length_of_its_scene(self) -> None:
        # «Who» declares the pose sound 2.8 seconds in, but moves it halfway through its scene:
        # lasting its minimum, 5 seconds, at 2.05 from its start.
        self.assertEqual([sound.at for sound in CATALOG["who"].sounds], [0.1, 2.8])
        post = {"name": "Lumen", "what": "Lampade."}
        scenes = [{"kind": "cover"}, {"kind": "who"}]
        who = compose.reel_plan(post, scenes).scenes[1]
        self.assertEqual((who.start, who.seconds), (3, 5))
        self.assertEqual(
            [(sound.id, sound.at, sound.seconds, sound.volume) for sound in who.sounds],
            [("sfx-name", 3.1, 2.1, 0.6), ("sfx-pose", 5.05, 0.72, 0.6)],
        )


class NeutralTest(unittest.TestCase):
    """The Scene Plan and the models are the Renderer's input: nothing in them is HyperFrames."""

    def test_a_sound_has_no_track_and_no_element_id(self) -> None:
        self.assertEqual(
            [field.name for field in dataclasses.fields(Sound)],
            ["id", "src", "seconds", "volume", "at", "fade_in", "fade_out", "role"],
        )

    def test_a_model_carries_no_track_numbers(self) -> None:
        names = {field.name for field in dataclasses.fields(models.Model)}
        self.assertEqual(names & {"music_track", "cut_track"}, set())


if __name__ == "__main__":
    unittest.main()
