"""Where each point of a character picture goes in a pose.

Shared by the app (rig.py, a coarse mesh) and tools/puppet.py (the slow, full-size recorder).
Every movement is a fixed field of directions times one number of the pose, so the fields are
worked out once per picture and a frame only adds them up. Lengths are eye distances, measured
from the midpoint between the eyes; x to the right, y down.
"""
import math

from .motion import HOP, LEAN, NOD, SHIFT, TILT, TURN

# Sideways parallax while the head turns: near parts travel further than far ones.
DEPTH = {"front hair": 1.3, "headwear": 1.2, "eyewear": 1.2, "nose": 1.25, "irides": 1.1, "mouth": 1.1,
         "eyewhite": 1.0, "eyelash": 1.0, "eyebrow": 1.0, "face": 0.9, "ears": 0.3, "earwear": 0.4,
         "back hair": -0.5}
NECK, HIPS = 1.15, 2.6  # heights the head and the body tilt around
HEAD = (0, -0.35, 1.55, 1.8)  # center and radii of the ball the face is bent over
LINKS = (0.0, 0.5, 1.1, 1.7, 2.4)  # how far below its root each hair link of motion.py hangs
GAZE = (0.05, 0.03)  # how far the irises travel
SWAY = (1.2, 2.1)  # back hair starts to swing this far sideways from the face, fully at the second


def smooth(value, start, end):
    t = min(max((value - start) / (end - start), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def bump(x, y, wide, tall):
    return math.exp(-(x / wide) ** 2 - (y / tall) ** 2)


def link_weight(down, i):
    """Share of hair link i in the lag at this depth (linear between the links)."""
    if down >= LINKS[-1]:
        return float(i == len(LINKS) - 1)
    for k in range(1, len(LINKS)):
        if down < LINKS[k]:
            share = max((down - LINKS[k - 1]) / (LINKS[k] - LINKS[k - 1]), 0.0)
            return share if i == k else 1 - share if i == k - 1 else 0.0
    return 0.0


def factors(pose):
    """The numbers of a pose that the fields of field() are multiplied with, in the same order."""
    lean, tilt = pose["lean"] * LEAN, pose["tilt"] * TILT
    return (math.cos(lean) - 1, math.sin(lean), math.cos(tilt) - 1, math.sin(tilt), pose["shift"] * SHIFT,
            pose["hop"] * HOP, pose["chest"], pose["neck"], pose["turn"] * TURN, pose["nod"] * NOD, pose["bob"],
            pose["brow"], pose["puff"], pose["height"] * pose["speak"], sum(pose["ahoge"]), *pose["hair"])


def field(tag, x, y, flat=True, sway=SWAY):
    """(sideways, downward, crown) of one point. The first two go with factors(); the crown is how
    much of an upward movement is held back there.

    flat: the face was not separated, so layers next to it must turn exactly as it does.
    """
    head = 1 - smooth(y, 0.85, 1.75)  # fades out over the collar
    above_hips = 1 - smooth(y, 1.6, 2.6)
    far = math.exp(-(x / 3) ** 2)  # far-out hair follows a tilt less up and down
    # Turn and nod: the middle of the face is nearest and travels furthest, so the picture
    # squeezes on the far side like a ball turning. Separated layers slide by their depth too.
    ball = max(1 - ((x - HEAD[0]) / HEAD[2]) ** 2 - ((y - HEAD[1]) / HEAD[3]) ** 2, 0) ** 2
    near = (0.35 + 0.65 * ball) * head
    if not flat and tag in DEPTH:
        near *= 0.6 + 0.4 * DEPTH[tag]
    # Bangs trail a little; the pull is centered between crown and brows.
    fringe = bump(x, y + 0.62, 0.95, 0.3) if tag in ("front hair", "whole") else 0.0
    # Brows, drawn on the same layer as the skin and bangs around them.
    brows = bump(abs(x) - 0.5, y + 0.42, 0.42, 0.2) if tag in ("whole", "eyebrow") else 0.0
    # Cheeks blow up, and the chin follows the jaw while speaking.
    cheeks = bump(abs(x) - 0.62, y - 0.55, 0.3, 0.28) * ((x > 0) - (x < 0))
    chin = bump(x, y - 0.95, 0.55, 0.22)
    hair, up = tag in ("back hair", "front hair", "whole"), max(-2.0 - y, 0)
    # Long hair at the sides hangs from the head; every link lags behind the one above.
    down, side = y + 0.5, 0.0
    if tag in ("back hair", "whole"):
        side = smooth(abs(x), *sway)
        if tag == "whole":
            # Further down this layer is body, which must not swing. The fade starts well below
            # the cut line (0.1), because a tilt carries the cut line itself up and down.
            side *= 1 - smooth(y, 0.45, 0.8)
    links = [link_weight(down, i) * side for i in range(1, len(LINKS))]
    lifted = -0.12 * ((x > 0) - (x < 0)) * smooth(down, 0, 2)
    # Body: the lean carries everything, breathing lifts the chest first and the head after it.
    dx = [x, -(y - HIPS), x * head, -(y - NECK) * head, 1.0,
          0.0, 0.014 * x * math.exp(-((y - 1.9) / 0.6) ** 2), 0.0, near, 0.0, 0.0,
          0.0, 0.085 * cheeks, 0.0, min(1.6 * up ** 1.5, 1.2) if hair else 0.0, *links]
    dx[-len(links)] += 0.6 * fringe
    dy = [y - HIPS, x, (y - NECK) * head * far, x * head * far, 0.0,
          -1.0, -0.034 * (1 - head) * above_hips, -0.026 * head * above_hips, 0.0, near,
          0.25 * fringe + (0.5 * smooth(up, 0, 0.6) if hair else 0.0) + 0.6 * smooth(down, 0, 1.8) * side,
          -0.05 * brows, 0.0, 0.16 * chin, 0.0, *(lifted * link for link in links)]
    # The tip of a cowlick already touches the top of the frame, so it bends instead of rising.
    return dx, dy, smooth(up, 0, 0.7) if hair else 0.0


def move(point, numbers):
    """(dx, dy) of a field() in the pose of these factors()."""
    dx = sum(a * b for a, b in zip(point[0], numbers))
    dy = sum(a * b for a, b in zip(point[1], numbers))
    return dx, dy - min(dy, 0.0) * point[2]
