"""Plays the motions live: what the character does next, which face it wears, how it speaks.

The app tells it what happens (feel, play, lips, say) and asks for a pose now and then with
advance(). Without being told anything it idles, with a small variation now and then.
"""
from __future__ import annotations

import random

from .lipsync import MouthLine, from_korean
from .motion import FACE_FORM, LAG, MOTIONS, STEP, SWAP_SHUT, Body, eyelid, marks_at, mouth_at, smooth, vowels

VARIATIONS = ("look", "look", "look", "hum", "hum", "yawn")  # between idle rounds, by frequency
VARIATION_CHANCE = 0.4
CALM = {"idle", "look", "hum", "yawn"}  # may be cut short by speaking
LONGEST_STEP = 0.25  # seconds; after a pause the character goes on where it was
AHEAD = 5.0          # a line without a voice moves the mouth at most this much longer


class Actor:
    def __init__(self, energy: float = 1.0, mirror: bool = False, lag: float = LAG, rng: random.Random | None = None) -> None:
        self.body = Body(energy, lag)
        self.rng = rng or random.Random()
        self.clock = 0.0
        self.motion, self.began, self.side = "idle", 0.0, -1 if mirror else 1
        self.mood = "neutral"
        self._own_line: MouthLine = []
        self._face, self._next_face, self._swap = "neutral", "neutral", -10.0
        self._line: MouthLine = []
        self._said = ""
        self._rest = 0.0

    # ----- what happens -----------------------------------------------------------------

    def play(self, name: str) -> None:
        self.motion, self.began = name, self.clock
        self.side = self.rng.choice((-1, 1))
        # Spoken lines come from the app; a yawn is the one mouth movement a motion brings itself.
        self._own_line = vowels(MOTIONS[name]["speech"]) if name == "yawn" else []

    def feel(self, expression: str) -> None:
        """Wear this expression from now on; the motion of the same name shows it off."""
        if expression not in FACE_FORM:
            return
        self.mood = expression
        if expression != "neutral":
            self.play(expression)

    def lips(self, line: MouthLine, late: float = 0.0) -> None:
        """Move the mouth to a line that started playing `late` seconds ago."""
        start = self.clock - late
        self._line = [(a + start, b + start, vowel) for a, b, vowel in line]
        self._begin_talking()

    def say(self, text: str) -> None:
        """Move the mouth to text that has no voice. A streamed text may be passed again as it grows."""
        grown = text.startswith(self._said) and self._said != ""
        added = text[len(self._said):] if grown else text
        self._said = text
        start = max(self.clock + 0.1, self._line[-1][1] if grown and self._line else 0.0)
        line = (self._line if grown else []) + from_korean(added, start)
        self._line = [part for part in line if part[1] <= self.clock + AHEAD]
        self._begin_talking()

    def hush(self) -> None:
        self._line, self._said = [], ""

    @property
    def speaking(self) -> bool:
        return bool(self._line)

    @property
    def calm(self) -> bool:
        return self.motion in CALM and not self.speaking

    def _begin_talking(self) -> None:
        if self._line and self.motion in CALM and self.mood == "neutral":
            self.play("talk")

    def _go_on(self) -> None:
        """The motion is over: pick the next one."""
        if self.mood == "thinking":
            self.play("thinking")
        elif self.speaking:
            self.play("talk")
        elif self.motion == "idle" and self.mood == "neutral" and self.rng.random() < VARIATION_CHANCE:
            self.play(self.rng.choice(VARIATIONS))
        else:
            self.play("idle")

    # ----- time -------------------------------------------------------------------------

    def _wanted_face(self, now: float) -> str:
        if self.mood != "neutral" or self.motion not in CALM:
            return self.mood
        face = "neutral"
        for start, name in MOTIONS[self.motion].get("faces", ()):
            face = name if now >= start else face
        return face

    def advance(self, seconds: float) -> dict:
        """Let time pass and return the pose to draw (see motion.py)."""
        self._rest += min(max(seconds, 0.0), LONGEST_STEP)
        while self._rest >= STEP:
            self._rest -= STEP
            self.clock += STEP
            if self.clock - self.began >= MOTIONS[self.motion]["seconds"]:
                self._go_on()
            while self._line and self._line[0][1] < self.clock - 0.3:
                self._line.pop(0)
            now = self.clock - self.began
            # Lips are shaped ahead of the sound.
            mouth = (mouth_at(self.clock + 0.03, self._line[:8]) if self._line
                     else mouth_at(now + 0.03, self._own_line))
            self.body.step(MOTIONS[self.motion], now, mouth, self.clock, side=self.side)
        now, motion = self.clock - self.began, MOTIONS[self.motion]
        since = self.clock - self._swap
        if since > SWAP_SHUT + 0.3:
            self._face = self._next_face
            wanted = self._wanted_face(now)
            if wanted != self._face:
                self._next_face, self._swap, since = wanted, self.clock, 0.0
        # The face changes behind closed lids.
        change = smooth((since - 0.08) / (SWAP_SHUT * 0.8)) if self._face != self._next_face else 0.0
        face = (self._next_face, self._next_face, 0.0) if change >= 1 else (self._face, self._next_face if change else self._face, change)
        lids = min(eyelid(now, motion["blinks"]), eyelid(since, (0.0,), SWAP_SHUT))
        return self.body.pose(now, self.clock, lids, face, marks_at(motion, now), motion.get("shiver", 0.0))
