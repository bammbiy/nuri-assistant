import random
import unittest
from pathlib import Path

from src.nuri_assistant.companion import PERSONAS
from src.nuri_assistant.puppet import bend, motion
from src.nuri_assistant.puppet.actor import CALM, Actor
from src.nuri_assistant.puppet.lipsync import from_korean, from_voicevox

try:
    import PIL
except ImportError:
    PIL = None

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def play(actor, seconds, fps=30):
    return [actor.advance(1 / fps) for _ in range(round(seconds * fps))]


class LipSyncTests(unittest.TestCase):
    def test_voicevox_timing(self):
        query = {"speedScale": 2.0, "prePhonemeLength": 0.1, "accent_phrases": [
            {"moras": [{"vowel": "o", "vowel_length": 0.1, "consonant_length": 0.1},
                       {"vowel": "N", "vowel_length": 0.2, "consonant_length": None},
                       {"vowel": "U", "vowel_length": 0.1}],
             "pause_mora": {"vowel": "pau", "vowel_length": 0.3}},
            {"moras": [{"vowel": "cl", "vowel_length": 0.1}], "pause_mora": None}]}
        line = from_voicevox(query)
        self.assertEqual([vowel for _, _, vowel in line], ["o", "n", "u", ".", "."])
        self.assertAlmostEqual(line[0][0], 0.1)  # (0.1 silence + 0.1 consonant) at double speed
        self.assertAlmostEqual(line[-1][1], 0.5)
        self.assertEqual(from_voicevox({}), [])

    def test_korean_vowels(self):
        def shapes(text):
            return "".join(vowel for _, _, vowel in from_korean(text))

        self.assertEqual(shapes("안녕하세요"), "aoaeo")
        self.assertEqual(shapes("밤. 왜?"), "an.e.")
        self.assertEqual(shapes("… ABC 12"), "")
        line = from_korean("가나", 2.0)
        self.assertEqual(line[0][0], 2.0)
        self.assertEqual(line[0][1], line[1][0])


class ActorTests(unittest.TestCase):
    def actor(self, **options):
        return Actor(rng=random.Random(3), **options)

    def test_idles_with_variations_and_stays_smooth(self):
        actor, seen, last = self.actor(), set(), None
        for _ in range(90 * 30):
            pose = actor.advance(1 / 30)
            seen.add(actor.motion)
            if last:
                self.assertLess(abs(pose["turn"] - last["turn"]), 0.25)
            last = pose
        self.assertLessEqual(seen, CALM)
        self.assertGreater(len(seen), 1)

    def test_mood_changes_the_face_behind_closed_lids_and_stays(self):
        actor = self.actor()
        play(actor, 1)
        actor.feel("angry")
        poses = play(actor, 9)
        for pose in poses:
            if 0 < pose["face"][2] < 1:
                self.assertLess(pose["open"], 0.12)
        self.assertEqual(poses[-1]["face"][:2], ("angry", "angry"))  # the motion is over, the mood is not
        self.assertTrue(any(pose["marks"] for pose in poses))
        actor.feel("neutral")
        self.assertEqual(play(actor, 1)[-1]["face"][:2], ("neutral", "neutral"))

    def test_interrupting_a_motion_does_not_jump(self):
        actor = self.actor()
        for name in ("happy", "sad", "angry", "surprised", "thinking"):
            before = play(actor, 0.7)[-1]
            actor.feel(name)
            after = actor.advance(1 / 30)
            for key in ("turn", "tilt", "nod", "hop", "lean"):
                self.assertLess(abs(after[key] - before[key]), 0.35, (name, key))

    def test_voice_line_moves_the_mouth_on_time(self):
        actor = self.actor()
        play(actor, 0.5)
        actor.lips([(0.0, 0.3, "."), (0.3, 0.6, "a")], late=0.1)
        self.assertEqual(actor.motion, "talk")
        heights = [pose["height"] for pose in play(actor, 1.5)]
        self.assertLess(max(heights[:4]), 0.03)
        self.assertGreater(max(heights[6:16]), 0.2)
        self.assertLess(heights[-1], 0.01)
        self.assertFalse(actor.speaking)

    def test_streamed_text_goes_on_where_it_was(self):
        actor = self.actor()
        actor.say("안녕")
        actor.say("안녕하세요")
        self.assertEqual([vowel for _, _, vowel in actor._line], list("aoaeo"))
        ends = [end for _, end, _ in actor._line]
        self.assertEqual(ends, sorted(ends))
        actor.say("가" * 500)
        self.assertLess(actor._line[-1][1], actor.clock + 5.1)
        actor.hush()
        self.assertFalse(actor.speaking)

    def test_long_pause_does_not_fast_forward(self):
        actor = self.actor()
        actor.advance(3600)
        self.assertLess(actor.clock, 1)

    def test_every_expression_has_a_motion(self):
        for name in motion.FACE_FORM:
            if name != "neutral":
                self.assertIn(name, motion.MOTIONS)


class BendTests(unittest.TestCase):
    def test_fields_match_the_factors_and_rest_is_still(self):
        rest = motion.Body().pose(0, 0)
        numbers = bend.factors(rest)
        for x, y in ((0, 0), (1.8, 1.2), (-0.5, -2.4), (0.6, 0.5)):
            across, down, _ = place = bend.field("whole", x, y)
            self.assertEqual((len(across), len(down)), (len(numbers),) * 2)
            self.assertLess(max(map(abs, bend.move(place, numbers))), 0.02)

    def test_hair_link_shares_add_up(self):
        for down in (0.5, 0.8, 1.5, 2.0, 2.4, 3.0):
            self.assertAlmostEqual(sum(bend.link_weight(down, i) for i in range(1, 5)), 1)
        self.assertEqual(sum(bend.link_weight(-1, i) for i in range(1, 5)), 0)


@unittest.skipUnless(PIL, "Pillow가 있어야 하는 테스트")
class RigTests(unittest.TestCase):
    def test_every_character_draws_every_expression(self):
        from src.nuri_assistant.puppet.rig import CUT, SIZE, Rig

        for persona_id in PERSONAS:
            rig = Rig(ASSETS / "characters" / persona_id / "puppet", ASSETS / "marks")
            self.assertEqual(set(rig.mouths), set(motion.FACE_FORM), persona_id)
            pictures = set()
            for name in motion.FACE_FORM:
                poses = motion.simulate("talk" if name == "neutral" else name, 5, rig.energy, rig.mirror, rig.lag)
                frame = rig.draw(poses[7])
                self.assertEqual(frame.size, SIZE)
                alpha = frame.getchannel("A")
                self.assertLessEqual({value for _, value in alpha.getcolors()}, {0, 255})  # Windows key color
                self.assertEqual(alpha.getbbox()[3], SIZE[1] - CUT)  # no gap above the chat box
                pictures.add(frame.tobytes())
            self.assertEqual(len(pictures), len(motion.FACE_FORM), persona_id)

    def test_eyes_do_not_fill_the_gaps_between_strands(self):
        from src.nuri_assistant.puppet.rig import Rig

        rig = Rig(ASSETS / "characters" / "shizuku" / "puppet", ASSETS / "marks")
        pose = dict(motion.Body().pose(0, 0), open=0.5)
        self.assertEqual(rig._face("neutral", pose).getchannel("A").tobytes(),
                         rig.faces["neutral"].getchannel("A").tobytes())


if __name__ == "__main__":
    unittest.main()
