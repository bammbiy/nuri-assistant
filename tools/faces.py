"""Faces for the 2.5D puppet: expressions from the character's expression sheet, mouth shapes
for speech and the little comic marks beside the head.

Used by tools/rough_layers.py (expression pictures) and tools/puppet.py (mouths and marks).
An expression only replaces the inside of the face on the bust picture, so hair, clothes and
their physics stay the same whatever the character feels.
"""
import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from build_frames import ASSETS, CHARACTERS, EXPRESSION_ORDER

MOUTH = (0.0, 0.62)       # usual place of the mouth, in eye distances from between the eyes
# Hands cover the chin in these shy panels: only eyes and blush are used, the mouth is drawn.
HANDS_UP = {("nuri", "shy"), ("sera", "shy"), ("akane", "shy")}
# Panels whose eyes are already closed (smiling arcs): no blinking, no gaze.
SHUT = {("nuri", "happy"), ("sera", "happy"), ("yuki", "happy"), ("sakura", "happy"), ("reika", "happy")}
# Panels drawn with a tilted head, turned upright by this many degrees so that lids and mouth
# fit (the motion tilts the head instead).
TILTED = {("sakura", "thinking"): 10, ("nuri", "thinking"): 5}
# Panels whose eyes sit beside the usual place: moved by this much, in eye distances.
NUDGED = {("sakura", "thinking"): (-0.17, -0.05)}
# Eyes and brows borrowed from another panel. Akane's shy panel has pinpoint pupils in blank
# eyes, a gag face that looks eerie once it moves; her blush is kept.
EYES_FROM = {("akane", "shy"): "sad"}
# Corners of the closed drawn mouth: 1 smile .. -1 frown.
FORM = {"neutral": 0.5, "happy": 1.0, "thinking": -0.2, "surprised": 0.1, "sad": -0.6, "angry": -0.7, "shy": -0.35}


def from_eyes(shape, mid, dist):
    rows, cols = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32)
    return (cols - mid[0]) / dist, (rows - mid[1]) / dist


def panel(name, expression, size, mid, dist):
    """The expression panel scaled and moved so that its eyes sit on the bust's eyes."""
    config = CHARACTERS[name]
    sheet = config["expressions"]
    index = EXPRESSION_ORDER.index(expression)
    own = sheet["dist"][expression] if isinstance(sheet["dist"], dict) else sheet["dist"]
    scale, dx, dy = sheet.get("adjust", {}).get(expression, (1, 0, 0))  # dx, dy in output px
    unit = dist / config["eye_px"]
    nudge_x, nudge_y = NUDGED.get((name, expression), (0, 0))
    k = dist / own * scale
    (x0, x1), (y0, y1) = sheet["columns"][index % 3], sheet["rows"][index // 3]
    picture = np.array(Image.open(ASSETS / name / sheet["sheet"]).convert("RGB"))[y0:y1, x0:x1]
    eye_x, eye_y = sheet["mids"][expression][0] - x0, sheet["mids"][expression][1] - y0
    move = cv2.getRotationMatrix2D((eye_x, eye_y), -TILTED.get((name, expression), 0), k)
    move[:, 2] += (mid[0] + dx * unit + nudge_x * dist - eye_x, mid[1] + dy * unit + nudge_y * dist - eye_y)
    return cv2.warpAffine(picture, move, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def is_skin(pixels):
    r, g, b = (pixels[..., i].astype(int) for i in range(3))
    return (r - b > 6) & (r >= g) & ((r + g + b) / 3 > 165)


def face_mask(bust, face, mid, dist, nudge=0):
    """Inside of the face: an oval over bangs and eyes, below them the skin inside both jaw lines."""
    x, y = from_eyes(bust.shape, mid, dist)
    oval = (x / 0.92) ** 2 + ((y - 0.2) / 0.78) ** 2 < 1
    skin = oval
    for picture in (bust, face):
        labels, _ = ndimage.label(is_skin(picture) & oval & (y > 0.15))
        own = labels == labels[int(mid[1] + 0.47 * dist), int(mid[0])]
        own = ndimage.binary_fill_holes(ndimage.binary_closing(own, iterations=4))
        skin = skin & ndimage.binary_erosion(own, iterations=6)
    inside = (oval & (y <= 0.3)) | (skin & (y > 0.2) & (y < 0.84))
    if nudge:  # the panel's side hair came along into the cheek
        inside &= ~((-np.sign(nudge) * x > 0.45) & (y > 0.17))
    return cv2.GaussianBlur(inside.astype(np.float32), (0, 0), 3.5)


def express(bust, name, expression, mid, dist):
    """The bust with another expression on its face (RGBA array)."""
    face = panel(name, expression, bust.shape[1::-1], mid, dist)
    if (name, expression) in EYES_FROM:
        eyes = panel(name, EYES_FROM[name, expression], bust.shape[1::-1], mid, dist)
        above = np.clip((0.22 - from_eyes(bust.shape, mid, dist)[1]) / 0.12, 0, 1)[..., None]
        face = (face * (1 - above) + eyes * above).astype(np.uint8)
    mask = face_mask(bust, face, mid, dist, NUDGED.get((name, expression), (0,))[0])
    if (name, expression) in HANDS_UP:
        fade = np.clip((0.56 - from_eyes(bust.shape, mid, dist)[1]) / 0.22, 0, 1)
        mask = mask * fade * fade * (3 - 2 * fade)
    out = bust.astype(np.float32)
    out[..., :3] = out[..., :3] * (1 - mask[..., None]) + face * mask[..., None]
    return out.clip(0, 255).astype(np.uint8)


def erase_mouth(bust, mid, dist):
    """(picture without its mouth, mouth center). Skin around the mouth is blurred over it."""
    x, y = from_eyes(bust.shape, mid, dist)
    near = (np.abs(x) < 0.4) & (y > 0.43) & (y < 0.86)
    pixels = bust[..., :3].astype(np.float32)
    ground = cv2.medianBlur(bust[..., :3].copy(), 5)
    skin = np.median(ground[near & is_skin(ground)], 0)
    odd = near & ((np.abs(pixels - skin).max(-1) > 34))
    # Blush and shade differ from the median too, but softly: keep only what has sharp edges.
    sharp = cv2.morphologyEx(pixels.mean(-1), cv2.MORPH_GRADIENT, np.ones((3, 3))) > 14
    labels, count = ndimage.label(ndimage.binary_dilation(odd & ndimage.binary_dilation(sharp, iterations=6), iterations=3))
    keep = np.zeros(count + 1, bool)
    for i in range(1, count + 1):
        blob = labels == i
        keep[i] = np.abs(x[blob]).min() < 0.16 and blob.sum() > 30
    mouth = ndimage.binary_dilation(keep[labels], iterations=3) & near
    if not mouth.any():
        return bust.copy(), MOUTH
    cy, cx = (np.mean(v) for v in np.nonzero(mouth & (np.abs(x) < 0.3)))
    known = (is_skin(bust) & ~mouth & (y < 0.88)).astype(np.float32)
    blur = lambda v: cv2.GaussianBlur(v, (0, 0), 0.09 * dist)
    fill = blur(pixels * known[..., None]) / np.maximum(blur(known), 1e-3)[..., None]
    cover = cv2.GaussianBlur(ndimage.binary_dilation(mouth, iterations=2).astype(np.float32), (0, 0), 1.5)[..., None]
    out = bust.copy()
    out[..., :3] = (pixels * (1 - cover) + fill * cover).clip(0, 255).astype(np.uint8)
    return out, (float((cx - mid[0]) / dist), float((cy - mid[1]) / dist))


def draw_mouth(picture, center, dist, width, height, form):
    """Draw a mouth: width and height in eye distances, form 1 smile .. -1 frown.

    Closed it is one tapered line; open it gets a dark inside, a tongue and upper teeth."""
    zoom = 4
    w, h = width * dist / 2, height * dist
    pad = int(0.45 * dist)
    cx, cy = center
    x0, y0 = int(cx) - pad, int(cy) - pad
    area = np.s_[y0:y0 + 2 * pad, x0:x0 + 2 * pad]
    t = np.linspace(-1, 1, 41)
    form = form * min(width / 0.28, 1)  # round vowels stay round
    curve = form * 0.05 * dist * (1 - 0.35 * min(height / 0.2, 1))
    # The jaw drops more than the lip rises. Corners go up in a smile.
    top = cy - 0.3 * h * (1 - np.abs(t) ** 2.6) + curve * (1 - 2 * t ** 2)
    bottom = top + h * (1 - np.abs(t) ** (2.6 + form * 0.6)) ** 0.72
    xs = cx + w * t
    at = lambda px, py: [((a - x0) * zoom, (b - y0) * zoom) for a, b in zip(px, py)]
    canvas = Image.fromarray(picture[area]).resize((2 * pad * zoom,) * 2, Image.LANCZOS)
    ink = (112, 48, 58, 255)
    if h > 0.02 * dist:
        inside = Image.new("L", canvas.size, 0)
        ImageDraw.Draw(inside).polygon(at(xs, top) + at(xs, bottom)[::-1], fill=255)
        fill = Image.new("RGBA", canvas.size, (150, 56, 72, 255))
        draw = ImageDraw.Draw(fill)
        tongue = (cx - 0.62 * w, cy + 0.36 * h + curve, cx + 0.62 * w, cy + 1.25 * h + curve)
        draw.ellipse([*at([tongue[0]], [tongue[1]])[0], *at([tongue[2]], [tongue[3]])[0]], fill=(236, 132, 140, 255))
        if width > 0.2:
            teeth = min(0.24 * h, 0.035 * dist)
            draw.polygon(at(xs, top) + at(xs, top + teeth)[::-1], fill=(255, 250, 248, 255))
        canvas.paste(fill, (0, 0), inside)
        ImageDraw.Draw(canvas).line(at(xs, bottom), fill=ink, width=round(0.013 * dist * zoom), joint="curve")
    draw = ImageDraw.Draw(canvas)
    thick = 0.011 * dist * (0.35 + 0.65 * (1 - t ** 2))
    draw.polygon(at(xs, top - thick) + at(xs, top + thick)[::-1], fill=ink)
    out = picture.copy()
    out[area] = np.array(canvas.resize((2 * pad,) * 2, Image.LANCZOS))
    return out


# Comic marks. Each draws itself around (0, 0) with size 1 = one eye distance.
RED, WHITE, DARK = (232, 58, 72, 255), (255, 255, 255, 255), (92, 58, 84, 255)


def _anger(line, disc, age):
    for turn in range(4):
        a = np.radians(90 * turn + 45)
        t = np.radians(np.linspace(-55, 55, 11))
        # Four arcs bulging toward the center: the popping vein.
        px, py = 0.42 * np.cos(a) - 0.21 * np.cos(a + t), 0.42 * np.sin(a) - 0.21 * np.sin(a + t)
        line(list(zip(px, py)), 0.07, RED)


def _exclaim(line, disc, age):
    line([(0.03, -0.38), (0, 0.06)], 0.13, RED)
    disc(-0.01, 0.27, 0.075, RED)


def _question(line, disc, age):
    a = np.radians(np.linspace(-200, 60, 16))
    hook = [(0.17 * np.cos(v), -0.2 + 0.17 * np.sin(v)) for v in a]
    line(hook + [(0, 0.08)], 0.09, (104, 110, 214, 255))
    disc(0, 0.27, 0.065, (104, 110, 214, 255))


def _note(line, disc, age):
    color = (240, 128, 160, 255)
    line([(0.08, 0.2), (0.08, -0.3), (0.24, -0.14)], 0.07, color)
    disc(0, 0.22, 0.11, color)


def _sweat(line, disc, age):
    color = (122, 190, 240, 255)
    for t in np.linspace(0, 1, 9):  # a drop: discs growing downward
        disc(0, -0.26 + 0.34 * t, 0.015 + 0.12 * t ** 1.4, color)


def _steam(line, disc, age):
    for x, y, r in ((-0.13, 0.08, 0.12), (0.1, 0.02, 0.15), (-0.02, -0.12, 0.1)):
        disc(x, y, r, (255, 214, 220, 255))


# name: (painter, place from between the eyes, drift per second)
MARKS = {
    "anger": (_anger, (-0.95, -1.3), (0, 0)), "exclaim": (_exclaim, (-1.75, -1.75), (0, 0)),
    "question": (_question, (-1.75, -1.7), (0, -0.05)), "note": (_note, (-1.8, -1.35), (-0.08, -0.22)),
    "sweat": (_sweat, (-1.12, -0.85), (0, 0.14)), "steam": (_steam, (-1.5, -1.6), (-0.1, -0.3)),
}


def draw_mark(frame, name, anchor, dist, age, left):
    """Paint a mark on an output frame. It pops in, breathes and shrinks away."""
    painter, _, _ = MARKS[name]
    pop = min(age / 0.12, 1) * (1 + 0.35 * np.exp(-age / 0.1) * np.sin(age * 18)) * min(left / 0.12, 1)
    size = pop * (1 + 0.06 * np.sin(age * 9)) * dist
    if size < 2:
        return frame
    zoom, half = 4, int(0.75 * dist)
    canvas = Image.new("RGBA", (2 * half * zoom,) * 2, (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    spot = lambda x, y: ((half + x * size) * zoom, (half + y * size) * zoom)
    shapes = []
    painter(lambda points, width, color: shapes.append(("line", points, width, color)),
            lambda x, y, r, color: shapes.append(("disc", (x, y), r, color)), age)
    for border, own in ((0.1, DARK), (0.065, WHITE), (0, None)):  # an outline keeps it readable on any hair
        for kind, where, width, color in shapes:
            if kind == "line":
                full = (width + 2 * border) * size * zoom
                draw.line([spot(*p) for p in where], fill=own or color, width=round(full))
                for p in where:  # round ends and corners
                    px, py = spot(*p)
                    draw.ellipse([px - full / 2, py - full / 2, px + full / 2, py + full / 2], fill=own or color)
            else:
                px, py = spot(*where)
                r = (width + border) * size * zoom
                draw.ellipse([px - r, py - r, px + r, py + r], fill=own or color)
    small = canvas.resize((2 * half,) * 2, Image.LANCZOS)
    layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    layer.paste(small, (round(anchor[0]) - half, round(anchor[1]) - half))
    return Image.alpha_composite(frame, layer)
