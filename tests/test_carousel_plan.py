"""The Scene Plan of the carousel: the slides in order, numbered, and the duration, without HTML."""

import unittest

from reelforge import compose

SLIDES = [
    {"kind": "copertina"},
    {"kind": "punto", "title": "Uno", "theme": "nero"},
    {"kind": "foto", "photo": "a.jpg"},
    {"kind": "chiusura"},
]


class CarouselPlanTest(unittest.TestCase):
    def test_the_slides_keep_their_order_and_their_number_of_the_total(self) -> None:
        plan = compose.carousel_plan(SLIDES)
        self.assertEqual(
            [(slide.block, slide.number) for slide in plan.slides],
            [("copertina", 1), ("punto", 2), ("foto", 3), ("chiusura", 4)],
        )
        self.assertEqual(plan.total, 4)
        self.assertEqual(plan.slides[1].slide, SLIDES[1])

    def test_each_slide_lasts_a_second_after_the_one_before_and_the_carousel_their_sum(
        self,
    ) -> None:
        plan = compose.carousel_plan(SLIDES)
        self.assertEqual(
            [(slide.start, slide.seconds) for slide in plan.slides],
            [(0, 1), (1, 1), (2, 1), (3, 1)],
        )
        self.assertEqual(plan.seconds, 4)

    def test_the_theme_is_the_one_the_slide_picks_or_the_fixed_one_of_its_block(self) -> None:
        # The cover and the closing have no fixed background: their block's own stays (None).
        plan = compose.carousel_plan(SLIDES)
        self.assertEqual([slide.theme for slide in plan.slides], [None, "nero", "nero", None])
        plan = compose.carousel_plan([{"kind": "chi", "theme": "lime"}, {"kind": "chi"}])
        self.assertEqual([slide.theme for slide in plan.slides], ["lime", "chiaro"])
