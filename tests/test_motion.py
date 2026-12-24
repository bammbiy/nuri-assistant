import sys
import unittest
from pathlib import Path
from unittest import mock

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import motion  # noqa: E402

sys.path.remove(TOOLS)


def biggest_gap(one, other):
    gap = 0.0
    for key, value in one.items():
        if key in ("face", "marks"):
            continue
        pairs = zip(value, other[key]) if isinstance(value, list) else [(value, other[key])]
        gap = max([gap] + [abs(a - b) for a, b in pairs])
    return gap


class MotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = {name: motion.simulate(name) for name in motion.MOTIONS}

    def test_frame_counts(self):
        for name, frames in self.frames.items():
            self.assertEqual(len(frames), round(motion.MOTIONS[name]["seconds"] * 30), name)
            self.assertNotIn(None, frames)

    def test_any_motion_can_follow_any_other(self):
        start = self.frames["idle"][0]
        for name, frames in self.frames.items():
            self.assertLess(biggest_gap(frames[0], start), 0.05, name)
            self.assertLess(biggest_gap(frames[-1], start), 0.08, name)

    def test_blink_closes_fully_and_opens_slower(self):
        lids = [frame["open"] for frame in self.frames["idle"]]
        self.assertEqual(max(lids), 1.0)
        shut = min(range(30, 45), key=lids.__getitem__)
        self.assertLess(lids[shut], 0.05)
        self.assertTrue(any(0.1 < value < 0.9 for value in lids[shut:shut + 8]))

    def test_body_follows_the_head(self):
        def halfway(key):  # frame at which the big turn at 4.4 s crosses the middle
            return next(i for i in range(132, 200) if self.frames["idle"][i][key] > 0)
        self.assertLess(halfway("gaze_x"), halfway("turn"))
        self.assertLess(halfway("turn"), halfway("lean"))

    def test_expressions_start_and_end_neutral(self):
        for name, frames in self.frames.items():
            for frame in (frames[0], frames[-1]):
                self.assertEqual(frame["face"][:2], ("neutral", "neutral"), name)
                self.assertEqual((frame["marks"], round(frame["speak"], 2)), ([], 0), name)

    def test_expression_changes_only_behind_closed_lids(self):
        for name, frames in self.frames.items():
            for frame in frames:
                if 0 < frame["face"][2] < 1:
                    self.assertLess(frame["open"], 0.12, name)
        shown = {face for frame in self.frames["angry"] for face in frame["face"][:2]}
        self.assertEqual(shown, {"neutral", "angry"})

    def test_mouth_follows_the_vowels(self):
        (start, middle, first), (again, end, second) = motion.vowels(((1.0, "a ~ i"),))
        self.assertEqual((start, first, second), (1.0, "a", "i"))
        self.assertEqual(middle, again)
        self.assertAlmostEqual(end, 1.0 + 3 * motion.MORA)
        talk = self.frames["talk"]
        self.assertGreater(max(frame["height"] for frame in talk), 0.2)
        self.assertLess(min(frame["height"] for frame in talk[15:60]), 0.03)  # shut in the pause
        self.assertEqual(max(frame["height"] for frame in self.frames["idle"]), 0)

    def test_open_vowels_carry_head_and_brows(self):
        still = dict(motion.MOTIONS["talk"], speech=())
        with mock.patch.dict(motion.MOTIONS, still=still):
            silent = motion.simulate("still")
        extra = [frame["brow"] - other["brow"] for frame, other in zip(self.frames["talk"], silent)]
        self.assertGreater(max(extra), 0.2)
        self.assertAlmostEqual(extra[0], 0, places=3)

    def test_yawn_shuts_the_eyes_while_the_mouth_is_widest(self):
        widest = max(self.frames["yawn"], key=lambda frame: frame["height"])
        self.assertGreater(widest["height"], 0.3)
        self.assertLess(widest["open"], 0.15)

    def test_mirror_and_energy(self):
        plain = self.frames["tilt"][40]
        mirrored = motion.simulate("tilt", mirror=True)[40]
        self.assertAlmostEqual(plain["tilt"], -mirrored["tilt"])
        self.assertAlmostEqual(plain["nod"], mirrored["nod"])
        self.assertLess(motion.simulate("tilt", energy=0.5)[40]["tilt"], plain["tilt"])


if __name__ == "__main__":
    unittest.main()
