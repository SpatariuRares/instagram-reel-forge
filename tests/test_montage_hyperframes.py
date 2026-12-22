"""The HyperFrames project of a montage reel: the assembled footage as one full-length <video>, the
cut voice as its audio, the opener and the inserts as brand-styled fragments over it and the
captions word by word in the band clear of the mouth and of the Instagram interface."""

import re
import unittest

from reelforge import hyperframes, plans

from .test_montage import VOICE_SECONDS, Post

# The band of the captions on the 1920 px canvas: 220 px from the top, 370 px from the bottom.
TOP, BOTTOM = 220, 1920 - 370


def tag(page: str, name: str, attribute: str) -> list[str]:
    """The start tags `<name …>` of `page` with `attribute` in them."""
    return [m[0] for m in re.finditer(rf"<{name}\b[^>]*>", page) if attribute in m[0]]


class MontageProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.post = Post(self)
        composed = self.post.composed()
        self.plan = plans.of(
            "clip", composed, self.post.content, [plans.REEL], out=self.post.out
        ).reel
        self.project = self.post.out / "clip/reel"
        self.project.mkdir(parents=True)
        hyperframes.HyperFrames().reel(self.project, composed, self.plan)
        self.page = (self.project / "index.html").read_text()

    def test_the_footage_is_one_full_length_video_without_its_own_sound(self) -> None:
        videos = tag(self.page, "video", "src=")
        self.assertEqual(len(videos), 1)
        video = videos[0]
        self.assertIn('src="assets/footage.mp4"', video)
        self.assertIn(f'data-start="0" data-duration="{VOICE_SECONDS:g}"', video)
        self.assertIn('data-media-start="0"', video)
        # The cleaned voice of the same cuts is the sound of the reel.
        self.assertIn(" muted", video)
        self.assertEqual((self.project / "assets/footage.mp4").read_bytes(), b"mp4")

    def test_the_voice_is_the_audio_of_the_reel(self) -> None:
        audio = tag(self.page, "audio", 'id="voiceover"')
        self.assertEqual(len(audio), 1)
        self.assertIn('src="assets/voice.wav"', audio[0])
        self.assertIn(f'data-duration="{VOICE_SECONDS:g}"', audio[0])
        self.assertIn(f'data-duration="{VOICE_SECONDS:g}"', tag(self.page, "div", 'id="root"')[0])

    def test_the_opener_is_a_voice_message_until_its_word(self) -> None:
        opener = tag(self.page, "section", 'data-block="montage-opener"')
        self.assertEqual(len(opener), 1)
        self.assertIn('data-start="0" data-duration="1.2"', opener[0])
        self.assertEqual(len(re.findall(r'class="bar"', self.page)), 32)
        self.assertIn('<div class="brand">', self.page)

    def test_each_insert_shows_its_image_from_its_word(self) -> None:
        panel = tag(self.page, "section", 'data-block="montage-panel"')
        card = tag(self.page, "section", 'data-block="montage-card"')
        self.assertEqual(len(panel), 1)
        self.assertEqual(len(card), 1)
        self.assertIn('data-start="2.6" data-duration="0.3"', panel[0])
        self.assertIn('data-zoom="1.45" data-zoom-x="0.4" data-zoom-y="0.2"', panel[0])
        self.assertIn('data-start="2.95" data-duration="0.5"', card[0])
        self.assertIn('src="assets/illustrations/lancio.png"', self.page)
        self.assertIn('src="assets/illustrations/grafica.png"', self.page)
        self.assertTrue((self.project / "assets/illustrations/lancio.png").is_file())
        self.assertIn(">anthropic.com<", self.page)

    def test_the_captions_go_word_by_word_with_their_times(self) -> None:
        groups = tag(self.page, "div", 'class="caption clip"')
        self.assertEqual(len(groups), len(self.plan.captions))
        words = re.findall(
            r'<span class="caption-word" data-at="([\d.]+)" data-on="0">([^<]*)</span>', self.page
        )
        self.assertEqual(
            [(float(at), text) for at, text in words[:4]],
            [(0.1, "Oh,"), (0.4, "senti"), (0.75, "qua:"), (1.2, "Claude")],
        )

    def test_the_captions_stay_in_the_band(self) -> None:
        style = re.search(r"&\.caption \{([^}]*)\}", self.page)[1]
        top = int(re.search(r"top: (\d+)px", style)[1])
        height = int(re.search(r"height: (\d+)px", style)[1])
        self.assertGreaterEqual(top, TOP)
        self.assertLessEqual(top + height, BOTTOM)
        # Near the upper third, away from the mouth.
        self.assertLess(top + height, 1920 / 3)


if __name__ == "__main__":
    unittest.main()
