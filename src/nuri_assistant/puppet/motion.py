"""Motion data and simulation of the 2.5D characters: what a rigged VTuber model does while idle.

Standard library only. The app plays it live (actor.py), tools/puppet.py records whole motions.

A motion is a short list of poses. The way they are played follows how Live2D models move:
the eyes go first, the head follows and overshoots a little, the body comes last, and hair is
a chain of pendulums dragged along by the head. Blinks sit on the turns and never at even
intervals. The timing and ranges were tuned after measuring public Live2D sample models
(blink 0.15-0.2 s, body 0.1-0.5 s behind the head, turn and tilt together).

Body.pose() and simulate() describe a frame as a dict:
    turn, nod, tilt     head, about -1..1 (right / down / toward the right shoulder)
    lean, shift, hop    body, about -1..1 (tilt / sideways / up)
    gaze_x, gaze_y      eyes, -1..1 (right / down)
    brow                eyebrows, 1 raised .. -1 lowered
    open                eyelids, 1 open .. 0 closed (poses set "droop", 0 awake .. 1 shut)
    chest, neck         breath 0..1, the head's copy a little later
    hair, ahoge         sideways lag of each chain link behind its root, in eye distances
    bob                 the same up and down, one number
    face                (expression, next expression, 0..1 how far the change is)
    speak               0 the mouth of the picture .. 1 the drawn, moving mouth
    width, height, form drawn mouth: size in eye distances, corners 1 up .. -1 down
    puff                cheeks blown up, 0..1
    marks               [(name, seconds since it appeared, seconds left)]
"""
import math

STEP = 1 / 120   # simulation step, seconds
WARMUP = 2       # loops played before the recorded one, so that the end meets the start
MOVE = 0.45      # seconds a pose change takes before the spring smooths it
EYE_LEAD = 0.14  # seconds the eyes are ahead of the head
BREATH = 10 / 3  # seconds per breath, stretched so that whole breaths fit the motion

# Springs: (speed, damping). Damping below 1 overshoots.
HEAD, BODY, EYES = (9.0, 0.72), (5.0, 0.8), (26.0, 0.9)
# Links from root to tip: later links are slower, so a wave runs down the hair.
HAIR = ((11.0, 0.5), (9.0, 0.42), (7.5, 0.38), (6.5, 0.36))
AHOGE = ((15.0, 0.3), (12.0, 0.24))
BOB = (10.0, 0.4)
LAG = 0.3        # hair never trails further than this: more would open gaps in the picture

# How far one unit of each parameter moves the top of the head sideways, in eye distances.
# bend.py uses the same numbers to draw, so the hair is dragged by what is really shown.
TURN, NOD, TILT, LEAN, SHIFT, HOP = 0.17, 0.12, math.radians(6), math.radians(2), 0.07, 0.16

# (seconds, pose). Values left out are 0. The first pose must be the rest pose, and a motion must
# return to it early enough to settle, so that any motion can follow any other.
REST = {}
MOTIONS = {
    "idle": dict(seconds=10, blinks=(1.0, 4.35, 4.75, 7.3), poses=(
        (0.0, REST),
        (1.0, dict(turn=-0.65, tilt=-0.5, nod=0.1, gaze_x=-0.8, lean=-0.5, shift=-0.5)),
        (2.9, dict(turn=-0.5, tilt=-0.7, nod=-0.15, gaze_x=-0.1, lean=-0.6, shift=-0.5)),
        (4.4, dict(turn=0.55, tilt=0.45, nod=0.25, gaze_x=0.6, gaze_y=0.2, lean=0.5, shift=0.5)),
        (6.0, dict(turn=0.65, tilt=0.75, nod=-0.2, gaze_x=0.2, gaze_y=-0.4, lean=0.7, shift=0.6, brow=0.5)),
        (7.3, dict(turn=0.05, tilt=0.1, nod=0.2)),
        (8.3, REST))),
    # Idle variations, to be mixed in now and then so that the loop is not noticed.
    "look": dict(seconds=6.5, blinks=(0.55, 2.5, 4.4), poses=(  # something over there? back to you
        (0.0, REST),
        (0.6, dict(turn=-1.05, tilt=-0.15, nod=0.05, gaze_x=-1.0, lean=-0.4, shift=-0.3)),
        (1.6, dict(turn=-1.1, tilt=-0.35, nod=-0.25, gaze_x=-0.9, gaze_y=-0.6, lean=-0.5, shift=-0.3, brow=0.7)),
        (2.5, dict(turn=1.05, tilt=0.2, nod=0.1, gaze_x=1.0, lean=0.4, shift=0.3)),
        (3.5, dict(turn=1.0, tilt=0.5, nod=0.3, gaze_x=0.8, gaze_y=0.5, lean=0.5, shift=0.3, brow=-0.2)),
        (4.4, dict(turn=0.05, tilt=0.3, nod=0.1, brow=0.4)), (5.2, REST))),
    "hum": dict(seconds=7, blinks=(), faces=((0.3, "happy"), (4.6, "neutral")), poses=(  # swaying to a tune
        (0.0, REST), *((0.5 + 0.5 * i, dict(tilt=side * 0.85, lean=side * 0.75, shift=side * 0.55, nod=0.12,
                                            brow=0.3)) for i, side in enumerate((1, -1) * 4)), (4.5, REST)),
        marks=((0.7, 2.2, "note"), (2.0, 3.5, "note"), (3.2, 4.5, "note"))),
    "yawn": dict(seconds=6.4, blinks=(4.05, 4.4), poses=(
        (0.0, REST), (0.3, dict(droop=0.45, nod=0.35, tilt=0.25)),
        (1.1, dict(droop=1.0, nod=-0.85, tilt=0.35, hop=0.25, lean=0.2, brow=0.9)),
        (2.6, dict(droop=0.6, nod=0.6, tilt=0.4, hop=-0.25, brow=-0.1)),
        (3.5, dict(droop=0.4, nod=0.75, tilt=0.3, hop=-0.2)), (4.05, dict(nod=0.1, brow=0.5)), (4.7, REST)),
        speech=((1.1, "u A ~ ~ ~ ~ ~ ~ ~ ~ o u"),)),
    "bow": dict(seconds=4.2, blinks=(2.0,), poses=(  # a small bow with the eyes closed
        (0.0, REST), (0.2, dict(nod=-0.3, hop=0.1)), (0.5, dict(nod=1.7, hop=-1.0, droop=1.0)),
        (1.5, dict(nod=1.6, hop=-0.95, droop=1.0)), (1.95, dict(nod=-0.1, tilt=0.35, brow=0.4)), (2.9, REST))),
    "nod": dict(seconds=3, blinks=(0.3,), poses=(
        (0.0, REST), (0.2, dict(nod=-0.35)), (0.42, dict(nod=1.0, hop=-0.15)), (0.72, dict(nod=-0.1)),
        (0.98, dict(nod=0.75, hop=-0.1)), (1.3, REST))),
    "tilt": dict(seconds=4.4, blinks=(0.25, 2.35), poses=(
        (0.0, REST),
        (0.25, dict(tilt=1.35, turn=0.35, nod=0.1, gaze_x=-0.3, gaze_y=-0.3, lean=0.6, shift=0.4, brow=0.8)),
        (1.4, dict(tilt=1.5, turn=0.3, nod=-0.1, gaze_y=-0.5, lean=0.7, shift=0.4, brow=0.6)),
        (2.3, REST))),
    "shake": dict(seconds=3, blinks=(0.2,), poses=(
        (0.0, REST), (0.2, dict(turn=-0.9, nod=0.2, lean=-0.2)), (0.5, dict(turn=0.95, nod=0.2, lean=0.2)),
        (0.8, dict(turn=-0.7, nod=0.15, lean=-0.15)), (1.1, dict(turn=0.35, nod=0.1)), (1.4, REST))),
    "bounce": dict(seconds=3.2, blinks=(1.35,), poses=(
        (0.0, REST), (0.1, dict(hop=-0.8, nod=0.3)), (0.32, dict(hop=0.6, tilt=0.7, lean=0.6, nod=-0.3)),
        (0.62, dict(hop=-0.7, nod=0.25)), (0.84, dict(hop=0.5, tilt=-0.7, lean=-0.6, nod=-0.3)),
        (1.15, dict(hop=-0.4, nod=0.2)), (1.4, REST))),
    # The ones below carry an expression and a spoken line (vowels of the words in quotes).
    "talk": dict(seconds=5.4, blinks=(1.35, 3.3), poses=(  # "konnichiwa, kyou mo ganbarimashou"
        (0.0, REST), (0.25, dict(nod=0.45, tilt=0.3, turn=0.2)), (0.75, dict(nod=-0.1, tilt=0.35, turn=0.3)),
        (1.35, dict(turn=-0.4, tilt=-0.4, nod=0.15, gaze_x=-0.2, lean=-0.3)), (1.9, dict(turn=-0.3, tilt=-0.35, nod=-0.15)),
        (2.5, dict(nod=0.6, tilt=0.1)), (2.9, dict(nod=0.0, tilt=0.45, turn=0.1, lean=0.3)), (3.7, REST)),
        speech=((0.3, "o n i i a ~ . . o ~ o . a n a i a o ~ ~"),)),
    "happy": dict(seconds=4.6, blinks=(), faces=((0.2, "happy"), (3.1, "neutral")), poses=(  # "yatta! ureshii desu"
        (0.0, REST), (0.25, dict(hop=-0.7, nod=0.3)), (0.5, dict(hop=0.6, tilt=0.5, lean=0.4, nod=-0.3)),
        (0.85, dict(hop=-0.4, nod=0.1)), (1.15, dict(tilt=0.8, lean=0.8, shift=0.6)),
        (1.75, dict(tilt=-0.8, lean=-0.8, shift=-0.6)), (2.35, dict(tilt=0.5, lean=0.5, shift=0.3)), (2.95, REST)),
        speech=((0.5, "a ~ a ~ . u e i ~ e u"),), marks=((0.55, 1.75, "note"), (1.6, 2.9, "note"))),
    "thinking": dict(seconds=5, blinks=(1.9,), faces=((0.25, "thinking"), (3.5, "neutral")), poses=(  # "uun, dou shiyou"
        (0.0, REST), (0.3, dict(tilt=1.0, turn=0.4, gaze_y=-0.5, lean=0.4)),
        (1.7, dict(tilt=1.2, turn=0.15, nod=-0.2, gaze_x=0.4, gaze_y=-0.6, lean=0.5)),
        (2.5, dict(tilt=0.7, turn=0.3, nod=0.2, lean=0.3)), (3.4, REST)),
        speech=((0.7, "u n ~ ~ ~"), (2.1, "o ~ i o ~")), marks=((0.6, 3.3, "question"),)),
    "surprised": dict(seconds=4, blinks=(1.75,), faces=((0.1, "surprised"), (2.5, "neutral")), poses=(  # "e! hontou?"
        (0.0, REST), (0.15, dict(hop=-0.6, nod=0.4)), (0.32, dict(hop=0.7, nod=-0.8, lean=-0.2, brow=1.0)),
        (0.6, dict(hop=0.0, nod=-0.6, brow=0.8)), (1.4, dict(nod=0.25, tilt=0.3, turn=0.2, brow=0.3)), (2.5, REST)),
        speech=((0.35, "e ~ ~ ~"), (1.4, "o n o ~")), marks=((0.25, 1.4, "exclaim"),)),
    "sad": dict(seconds=5.6, blinks=(2.3,), faces=((0.3, "sad"), (4.0, "neutral")), shiver=0.5, poses=(  # "gomen nasai..."
        (0.0, REST), (0.35, dict(nod=0.9, tilt=-0.4, gaze_y=0.5, hop=-0.3)),
        (1.7, dict(nod=1.0, tilt=-0.7, turn=-0.3, gaze_y=0.6, hop=-0.4, lean=-0.3)),
        (2.6, dict(nod=0.4, tilt=-0.5, turn=0.1, gaze_y=-0.4, hop=-0.2)), (3.9, REST)),
        speech=((0.9, "o ~ e n . a ~ a i ~"),), marks=((1.0, 2.6, "sweat"),)),
    "angry": dict(seconds=5.6, blinks=(1.0,), faces=((0.15, "angry"), (4.0, "neutral")), poses=(  # "mou! shiranai!" hmph
        (0.0, REST), (0.2, dict(nod=0.5, hop=-0.4)), (0.45, dict(nod=-0.2, hop=0.5, turn=0.2)),
        (0.7, dict(turn=-0.6, nod=0.5, tilt=-0.2, hop=-0.1)), (1.0, dict(turn=0.6, nod=0.5, tilt=0.2)),
        (1.3, dict(turn=-0.5, nod=0.4, hop=-0.2)), (1.65, dict(nod=0.7, hop=-0.3, brow=-0.6)),
        (2.0, dict(turn=1.2, nod=-0.7, tilt=-0.6, gaze_x=0.6, lean=-0.4, puff=1.0)),
        (2.9, dict(turn=1.1, nod=-0.5, tilt=-0.5, gaze_x=-0.9, lean=-0.4, puff=1.0)), (3.9, REST)),
        speech=((0.4, "o ~ u . i a a i"),), marks=((0.35, 3.7, "anger"),)),
    "shy": dict(seconds=5.4, blinks=(2.2, 2.6), faces=((0.25, "shy"), (3.9, "neutral")), shiver=1.0, poses=(  # "a, ano... arigatou"
        (0.0, REST), (0.3, dict(turn=-0.7, nod=0.6, tilt=-0.4, gaze_x=-0.8, gaze_y=0.3, lean=-0.4, shift=-0.3)),
        (1.6, dict(turn=-0.4, nod=0.4, tilt=-0.6, gaze_x=0.9, gaze_y=-0.1, lean=-0.4, shift=0.2)),
        (2.6, dict(turn=0.3, nod=0.7, tilt=0.5, gaze_y=0.3, lean=0.3)), (3.8, REST)),
        speech=((0.7, "a . a o ~ . . a i a o ~"),), marks=((0.5, 1.9, "steam"), (1.7, 3.2, "steam"))),
}
POSED = ("turn", "nod", "tilt", "gaze_x", "gaze_y", "lean", "shift", "hop", "puff", "brow", "droop")
QUICK = ("hop", "puff", "brow", "droop")  # legs push at once instead of trailing behind the head
STRESS = dict(nod=0.22, brow=0.55)  # open vowels carry the head and the brows along


# Expressions change behind closed lids, the way rigs hide a swap.
SWAP_SHUT = 0.12     # seconds the lids stay down for it
FACE_FORM = {"neutral": 0.5, "happy": 1.0, "thinking": -0.2, "surprised": 0.1, "sad": -0.6, "angry": -0.7,
             "shy": -0.35}
# Mouth (width, height) for the five Japanese vowels and n; consonants are too short to draw.
VOWELS = {"a": (0.34, 0.27), "i": (0.35, 0.085), "u": (0.16, 0.11), "e": (0.31, 0.16), "o": (0.21, 0.20),
          "n": (0.18, 0.0), "A": (0.31, 0.36),  # "A" is a yawn
          ".": (0.20, 0.0)}
MORA = 0.13          # seconds per letter of a speech line; "~" holds the vowel before it
MOUTH = (32.0, 0.85)


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def target(poses, name, now, move=MOVE):
    """The value a parameter is heading for: poses held, with eased changes between them."""
    value = poses[0][1].get(name, 0.0)
    for (start, pose), following in zip(poses[1:], [*poses[2:], None]):
        if now < start:
            break
        length = min(move, following[0] - start) if following else move
        value += (pose.get(name, 0.0) - value) * smooth((now - start) / length)
    return value


def eyelid(now, blinks, shut=0.05):
    """Lids close fast, rest a moment and open more slowly."""
    lids = 1.0
    for start in blinks:
        t = now - start
        if 0 <= t < 0.24 + shut:
            lids = min(lids, 1 - smooth(t / 0.08) if t < 0.08 else smooth((t - 0.08 - shut) / 0.16))
    return lids


def face_at(now, faces):
    """(expression, next one, progress) from ((seconds, expression), ...)."""
    current = "neutral"
    for start, face in faces:
        done = (now - start - 0.08) / (SWAP_SHUT * 0.8)
        if done >= 1:
            current = face
        elif done > 0:
            return current, face, smooth(done)
    return current, current, 0.0


def vowels(speech):
    """[(start, end, vowel)] of ((seconds, "o n i i . a ~"), ...)."""
    out = []
    for start, line in speech:
        for letter in line.split():
            if letter == "~":
                out[-1] = (out[-1][0], start + MORA, out[-1][2])
            else:
                out.append((start, start + MORA, letter))
            start += MORA
    return out


def mouth_at(now, spoken):
    """(speaking, width, height) the mouth is heading for; each vowel relaxes toward its end."""
    for start, end, vowel in spoken:
        if start <= now < end:
            width, height = VOWELS[vowel]
            return 1.0, width, height * (1 - 0.35 * smooth((now - end + 0.06) / 0.06))
    around = any(start - 0.08 <= now < end + 0.15 for start, end, _ in spoken)
    return float(around), 0.2, 0.0


def breath(now, period=BREATH):
    phase = now / period % 1
    return smooth(phase / 0.42) if phase < 0.42 else 1 - smooth((phase - 0.42) / 0.58)


class Spring:
    def __init__(self):
        self.value = self.speed = 0.0

    def pull(self, goal, spring):
        rate, damping = spring
        self.speed += (rate * rate * (goal - self.value) - 2 * damping * rate * self.speed) * STEP
        self.value += self.speed * STEP
        return self.value


def drift(now, seconds, seed):
    """Tiny wandering that keeps a held pose alive; zero at both ends of the motion."""
    t = 2 * math.pi * now / seconds
    return (math.sin(2 * t + seed) + 0.6 * math.sin(3 * t + 2.1 * seed)) * math.sin(t / 2) ** 2


class Body:
    """The springs of one character: feed it a motion step by step, ask it for the pose."""

    def __init__(self, energy=1.0, lag_limit=LAG):
        self.energy, self.lag_limit = energy, lag_limit
        self.springs = {key: Spring() for key in POSED}
        self.hair, self.ahoge, self.bob = [Spring() for _ in HAIR], [Spring() for _ in AHOGE], Spring()
        self.wide, self.tall, self.talking = Spring(), Spring(), Spring()
        self.wide.value = VOWELS["."][0]
        self.lag, self.lift = ([0.0] * len(HAIR), [0.0] * len(AHOGE)), 0.0

    def step(self, motion, now, mouth, clock, period=BREATH, side=1):
        """Advance by STEP. now: seconds into the motion; mouth: from mouth_at(); clock: for the breeze."""
        seconds, poses, energy = motion["seconds"], motion["poses"], self.energy
        speaking, width, height = mouth
        stress = min(height / VOWELS["a"][1], 1)
        value = {}
        for i, key in enumerate(POSED):
            if key.startswith("gaze"):
                goal, spring = target(poses, key, now + EYE_LEAD, 0.12), EYES
            else:
                wander = 0.0 if key in QUICK else 0.07 * drift(now, seconds, i * 1.7)
                goal = target(poses, key, now, 0.2 if key in QUICK else MOVE) + wander + STRESS.get(key, 0) * stress
                goal *= 1 if key == "droop" else energy
                spring = BODY if key in ("lean", "shift") else (14.0, 0.7) if key in QUICK else HEAD
            sign = 1 if key in ("nod", "gaze_y", *QUICK) else side
            value[key] = self.springs[key].pull(goal * sign, spring)
        self.talking.pull(speaking, MOUTH)
        self.wide.pull(width, MOUTH)
        self.tall.pull(height * (0.8 + 0.2 * energy), MOUTH)
        wind = 0.02 * math.sin(2 * math.pi * clock / period) * energy
        root = value["turn"] * TURN * 0.6 + value["tilt"] * TILT * 2 + value["lean"] * LEAN * 3 + value["shift"] * SHIFT
        chain = []
        for springs_of, kinds in ((self.hair, HAIR), (self.ahoge, AHOGE)):
            goal, lag = root, []
            for i, (link, kind) in enumerate(zip(springs_of, kinds)):
                goal = link.pull(goal + wind * (i + 1) / len(kinds), kind)
                lag.append(self.lag_limit * math.tanh((goal - root) / self.lag_limit))
            chain.append(lag)
        height = value["nod"] * NOD * 0.6 - value["hop"] * HOP
        self.bob.pull(height, BOB)
        self.lag, self.lift = chain, self.bob.value - height

    def pose(self, now, clock, lids=1.0, face=("neutral", "neutral", 0.0), marks=(), shiver=0.0, period=BREATH):
        value = {key: spring.value for key, spring in self.springs.items()}
        before, after, change = face
        form = FACE_FORM[before] + (FACE_FORM[after] - FACE_FORM[before]) * change
        shiver *= after != "neutral" or before != "neutral"
        value["gaze_x"] += 0.10 * shiver * math.sin(2 * math.pi * 6.5 * now)
        value["shift"] += 0.05 * shiver * math.sin(2 * math.pi * 5 * now)
        return dict(value, face=face, form=form, marks=list(marks), speak=min(max(self.talking.value, 0.0), 1.0),
                    width=self.wide.value, height=max(self.tall.value, 0.0),
                    open=min(lids, min(max(1 - value["droop"], 0.0), 1.0)), chest=breath(clock, period),
                    neck=breath(clock - 0.25, period), hair=self.lag[0], ahoge=self.lag[1], bob=self.lift)


def marks_at(motion, now):
    return [(mark, now - start, end - now) for start, end, mark in motion.get("marks", ()) if start <= now < end]


def simulate(name="idle", fps=30, energy=1.0, mirror=False, lag_limit=LAG):
    """A whole motion as a list of poses, one per frame."""
    motion = MOTIONS[name]
    seconds = motion["seconds"]
    period = seconds / round(seconds / BREATH)
    body = Body(energy, lag_limit)
    faces, blinks, spoken = motion.get("faces", ()), motion["blinks"], vowels(motion.get("speech", ()))
    swaps = [start for start, _ in faces]
    # The idle loop runs until it repeats itself; a reaction starts from a settled idle.
    steps = round(seconds / STEP)
    loops = WARMUP if name == "idle" else 0
    frames, count = [], round(seconds * fps)
    for step in range(-loops * steps, steps):
        now = (step % steps) * STEP
        # Lips are shaped ahead of the sound.
        body.step(motion, now, mouth_at(now + 0.03, spoken), now, period, -1 if mirror else 1)
        if step >= 0 and len(frames) < count and step * STEP >= len(frames) / fps - 1e-9:
            lids = min(eyelid(now, blinks), eyelid(now, swaps, SWAP_SHUT))
            frames.append(body.pose(now, now, lids, face_at(now, faces), marks_at(motion, now),
                                    motion.get("shiver", 0), period))
    return frames
