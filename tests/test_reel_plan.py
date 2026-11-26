"""The Scene Plan of the reel, as data: the scenes in order with their start and length, the cuts,
the music, the Voiceover and the total. No HTML: the plan is what the Renderer receives."""

import dataclasses
import unittest
from pathlib import Path

from reelforge import compose, models
from reelforge.voiceover import Voiceover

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
    model = models.model_of(POST)
    return compose.reel_plan(POST, model.reel(POST), model, voiceover)


class ReelPlanTest(unittest.TestCase):
    def test_each_scene_lasts_as_its_block_says_one_after_the_other(self) -> None:
        reel = plan()
        self.assertEqual(
            [scene.block for scene in reel.scenes], ["copertina", "punto", "punto", "chiusura"]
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
        self.assertIs(reel.voiceover, VOICEOVER)
        self.assertIsNone(plan().voiceover)

    def test_a_cut_starts_half_a_wipe_before_each_scene_after_the_first(self) -> None:
        model = dataclasses.replace(models.model_of(POST), cut_track=lambda n: 10 + n)
        reel = compose.reel_plan(POST, model.reel(POST), model)
        self.assertEqual([cut.start for cut in reel.cuts], [2.75, 6.75, 15.75])
        # The wipe colours take turns, from the action one; each whoosh on the model's track.
        self.assertEqual([cut.colour for cut in reel.cuts], ["action", "accent", "action"])
        self.assertEqual([cut.track for cut in reel.cuts], [11, 12, 13])
        voiced = plan(VOICEOVER)
        self.assertEqual([cut.start for cut in voiced.cuts], [2.25, 6, 9.55])

    def test_the_music_lasts_as_the_reel_and_plays_under_the_voiceover(self) -> None:
        music = plan().music
        # On the track of the explainer model, alone.
        self.assertEqual((music.seconds, music.track, music.under_voiceover), (19, 4, False))
        music = plan(VOICEOVER).music
        self.assertEqual((music.seconds, music.track, music.under_voiceover), (12.8, 4, True))

    def test_a_sound_plays_at_its_offset_from_the_start_of_its_scene(self) -> None:
        # «Who» lasts its minimum, 5 seconds: the pose sound halfway, at 2.05 from its start.
        post = {"name": "Lumen", "what": "Lampade."}
        scenes = [{"kind": "copertina"}, {"kind": "chi"}]
        who = compose.reel_plan(post, scenes, models.SPIEGAZIONE).scenes[1]
        self.assertEqual((who.start, who.seconds), (3, 5))
        self.assertEqual(who.sounds, {"sfx-pose": 2.05})
        self.assertEqual(who.sound_at("sfx-pose", 2.8), 5.05)
        # A sound the block does not time plays at the offset written in its fragment.
        self.assertEqual(who.sound_at("sfx-name", 0.1), 3.1)


if __name__ == "__main__":
    unittest.main()
