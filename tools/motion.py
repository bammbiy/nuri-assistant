"""Motion data and simulation for tools/puppet.py: what a rigged VTuber model does while idle.

Standard library only, so the app can use it later without extra packages.

A motion is a short list of poses. The way they are played follows how Live2D models move:
the eyes go first, the head follows and overshoots a little, the body comes last, and hair is
a chain of pendulums dragged along by the head. Blinks sit on the turns and never at even
intervals. The timing and ranges were tuned after measuring public Live2D sample models
(blink 0.15-0.2 s, body 0.1-0.5 s behind the head, turn and tilt together).

simulate() returns one dict per frame:
    turn, nod, tilt     head, about -1..1 (right / down / toward the right shoulder)
    lean, shift, hop    body, about -1..1 (tilt / sideways / up)
    gaze_x, gaze_y      eyes, -1..1 (right / down)
    open                eyelids, 1 open .. 0 closed
    chest, neck         breath 0..1, the head's copy a little later
    hair, ahoge         sideways lag of each chain link behind its root, in eye distances
    bob                 the same up and down, one number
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

# How far one unit of each parameter moves the top of the head sideways, in eye distances.
# puppet.py uses the same numbers to draw, so the hair is dragged by what is really shown.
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
        (6.0, dict(turn=0.65, tilt=0.75, nod=-0.2, gaze_x=0.2, gaze_y=-0.4, lean=0.7, shift=0.6)),
        (7.3, dict(turn=0.05, tilt=0.1, nod=0.2)),
        (8.3, REST))),
    "nod": dict(seconds=3, blinks=(0.3,), poses=(
        (0.0, REST), (0.2, dict(nod=-0.35)), (0.42, dict(nod=1.0, hop=-0.15)), (0.72, dict(nod=-0.1)),
        (0.98, dict(nod=0.75, hop=-0.1)), (1.3, REST))),
    "tilt": dict(seconds=4.4, blinks=(0.25, 2.35), poses=(
        (0.0, REST),
        (0.25, dict(tilt=1.35, turn=0.35, nod=0.1, gaze_x=-0.3, gaze_y=-0.3, lean=0.6, shift=0.4)),
        (1.4, dict(tilt=1.5, turn=0.3, nod=-0.1, gaze_y=-0.5, lean=0.7, shift=0.4)),
        (2.3, REST))),
    "shake": dict(seconds=3, blinks=(0.2,), poses=(
        (0.0, REST), (0.2, dict(turn=-0.9, nod=0.2, lean=-0.2)), (0.5, dict(turn=0.95, nod=0.2, lean=0.2)),
        (0.8, dict(turn=-0.7, nod=0.15, lean=-0.15)), (1.1, dict(turn=0.35, nod=0.1)), (1.4, REST))),
    "bounce": dict(seconds=3.2, blinks=(1.35,), poses=(
        (0.0, REST), (0.1, dict(hop=-0.8, nod=0.3)), (0.32, dict(hop=0.6, tilt=0.7, lean=0.6, nod=-0.3)),
        (0.62, dict(hop=-0.7, nod=0.25)), (0.84, dict(hop=0.5, tilt=-0.7, lean=-0.6, nod=-0.3)),
        (1.15, dict(hop=-0.4, nod=0.2)), (1.4, REST))),
}
POSED = ("turn", "nod", "tilt", "gaze_x", "gaze_y", "lean", "shift", "hop")
QUICK = ("hop",)  # legs push at once instead of trailing behind the head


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


def eyelid(now, blinks):
    """Lids close fast, rest a moment and open more slowly."""
    for start in blinks:
        t = now - start
        if 0 <= t < 0.29:
            if t < 0.08:
                return 1 - smooth(t / 0.08)
            return smooth((t - 0.13) / 0.16)
    return 1.0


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


def simulate(name="idle", fps=30, energy=1.0, mirror=False):
    motion = MOTIONS[name]
    seconds, poses = motion["seconds"], motion["poses"]
    side = -1 if mirror else 1
    period = seconds / round(seconds / BREATH)
    springs = {key: Spring() for key in POSED}
    hair, ahoge, bob = [Spring() for _ in HAIR], [Spring() for _ in AHOGE], Spring()
    # The idle loop runs until it repeats itself; a reaction starts from a settled idle.
    steps = round(seconds / STEP)
    loops = WARMUP if name == "idle" else 0
    frames, count = [], round(seconds * fps)
    for step in range(-loops * steps, steps):
        now = (step % steps) * STEP
        if step >= 0 and len(frames) < count and step * STEP >= len(frames) / fps - 1e-9:
            frames.append(None)  # filled below, after this step
        value = {}
        for i, key in enumerate(POSED):
            if key.startswith("gaze"):
                goal, spring = target(poses, key, now + EYE_LEAD, 0.12), EYES
            else:
                wander = 0.0 if key == "hop" else 0.07 * drift(now, seconds, i * 1.7)
                goal = (target(poses, key, now, 0.2 if key == "hop" else MOVE) + wander) * energy
                spring = BODY if key in ("lean", "shift") else (14.0, 0.7) if key in QUICK else HEAD
            sign = 1 if key in ("nod", "gaze_y", "hop") else side
            value[key] = springs[key].pull(goal * sign, spring)
        wind = 0.02 * math.sin(2 * math.pi * now / period) * energy
        root = value["turn"] * TURN * 0.6 + value["tilt"] * TILT * 2 + value["lean"] * LEAN * 3 + value["shift"] * SHIFT
        chain = []
        for springs_of, kinds in ((hair, HAIR), (ahoge, AHOGE)):
            goal, lag = root, []
            for i, (link, kind) in enumerate(zip(springs_of, kinds)):
                goal = link.pull(goal + wind * (i + 1) / len(kinds), kind)
                lag.append(goal - root)
            chain.append(lag)
        height = value["nod"] * NOD * 0.6 - value["hop"] * HOP
        bob.pull(height, BOB)
        if frames and frames[-1] is None:
            frames[-1] = dict(value, open=eyelid(now, motion["blinks"]), chest=breath(now, period),
                              neck=breath(now - 0.25, period), hair=chain[0], ahoge=chain[1], bob=bob.value - height)
    return frames
