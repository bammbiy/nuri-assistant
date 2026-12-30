"""The manga look: kits per assistant and the geometry of panels and balloons."""

import math
import unittest

from src.nuri_assistant.companion import PERSONAS
from src.nuri_assistant.manga import INK, KITS, get_kit, shapes
from src.nuri_assistant.manga.kit import balloon_kind


def luminance(color: str) -> float:
    def linear(value: int) -> float:
        share = value / 255
        return share / 12.92 if share <= 0.04045 else ((share + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(int(color[i:i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def inside(point, polygon) -> bool:
    x, y = point
    hit = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


class KitTest(unittest.TestCase):
    def test_every_assistant_has_her_own_kit(self) -> None:
        self.assertEqual(set(KITS), set(PERSONAS))
        self.assertEqual(len({kit.motif for kit in KITS.values()}), len(KITS))
        self.assertEqual(len({kit.spot for kit in KITS.values()}), len(KITS))
        for kit in KITS.values():
            self.assertTrue(kit.pick and kit.free_day and kit.late and kit.hit and kit.done)
        self.assertIs(get_kit("someone-new"), KITS["nuri"])

    def test_ink_reads_on_every_colour(self) -> None:
        for name, kit in KITS.items():
            contrast = (luminance(kit.spot) + 0.05) / (luminance(INK) + 0.05)
            self.assertGreater(contrast, 4.5, name)


class ShapeTest(unittest.TestCase):
    def test_neighbouring_panels_keep_the_gutter(self) -> None:
        for name, kit in KITS.items():
            for index in range(3):
                upper = shapes.panel(kit, 0, 100, index, 10, 430)
                lower = shapes.panel(kit, 100, 200, index + 1, 10, 430)
                count = len(shapes.edge(kit, 0, 0, 10, 430))
                for (x1, y1), (x2, y2) in zip(upper[count:][::-1], lower[:count]):
                    self.assertEqual(x1, x2, name)
                    self.assertAlmostEqual(y2 - y1, kit.gap, msg=name)

    def test_split_panels_do_not_overlap(self) -> None:
        whole = [(10, 5), (470, 15), (470, 200), (10, 200)]
        left, right = shapes.split(whole, 260, 6, 8)
        self.assertAlmostEqual(right[0][0] - left[1][0], 8)
        self.assertAlmostEqual(right[3][0] - left[2][0], 8)

    def test_text_fits_inside_every_balloon(self) -> None:
        for kind in ("normal", "joy", "angry", "whisper"):
            for tw, th in ((60, 18), (200, 36), (300, 54), (300, 160)):
                w, h, power = shapes.balloon_size(tw, th, kind)
                outline = shapes.balloon(0, 0, w, h, kind, power)
                for sx in (-1, 0, 1):
                    for sy in (-1, 1):
                        corner = (w / 2 + sx * tw / 2, h / 2 + sy * th / 2)
                        self.assertTrue(inside(corner, outline), (kind, tw, th, corner))

    def test_tail_ends_at_the_speaker(self) -> None:
        tail = shapes.tail((100, 50), (20, 90))
        self.assertLess(min(math.dist(point, (20, 90)) for point in tail), 0.01)

    def test_balloon_follows_the_expression(self) -> None:
        self.assertEqual([balloon_kind(mood) for mood in ("neutral", "happy", "angry", "shy")], ["normal", "joy", "angry", "whisper"])

    def test_patterns_and_bursts_for_every_kit(self) -> None:
        for kit in KITS.values():
            self.assertTrue(shapes.pattern(kit.motif, 0, 0, 200, 100))
            self.assertTrue(shapes.burst(kit, 200, 50, 400, 100))
        for persona_id in ("yuki", "hinata", "sakura"):  # stickers stay on the edges, off the rows of text
            for sticker in shapes.burst(KITS[persona_id], 200, 73, 400, 146):
                middle = sum(y for _x, y in sticker) / len(sticker)
                self.assertTrue(middle < 20 or middle > 126, (persona_id, middle))


if __name__ == "__main__":
    unittest.main()
