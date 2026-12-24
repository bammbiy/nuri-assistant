"""Turn a layered character picture into looping 2.5D animations (trial tool).

    pip install -r tools/requirements-frames.txt
    python tools/puppet.py nuri.psd out/                      # PSD written by See-through
    python tools/puppet.py layers/ out/ --eyes 452.8 360 125  # folder of same-size PNG layers
    python tools/puppet.py layers/ out/ --eyes ... --motion nod   # or tilt, shake, bounce, all

Writes out/idle_000.png ... (same size and eye position as the frames of build_frames.py)
and out/idle.webp as a preview. Layers are named after See-through's tags ("back hair", "face",
"irides", ...). In a folder, "00 back hair.png", "01 whole.png" sort from back to front, and
a "whole" layer means everything that was not separated. "whole_blink.png" beside
"whole.png" supplies the closed lids; the open eyes are squashed over it on the way down.
tools/rough_layers.py makes such folders from the character sheets.

How the character moves over time is in tools/motion.py; this file only bends the picture.
"""
import argparse
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

from build_frames import CHARACTERS, H, W, clean, place
from key_alpha import FADE_ROWS, key_alpha
from motion import HOP, LEAN, MOTIONS, NOD, SHIFT, TILT, TURN, simulate

FPS = 30
EYE_PX = CHARACTERS["nuri"]["eye_px"]  # output eye distance, shared by every character

# Sideways parallax while the head turns: near parts travel further than far ones.
DEPTH = {"front hair": 1.3, "headwear": 1.2, "eyewear": 1.2, "nose": 1.25, "irides": 1.1, "mouth": 1.1,
         "eyewhite": 1.0, "eyelash": 1.0, "eyebrow": 1.0, "face": 0.9, "ears": 0.3, "earwear": 0.4,
         "back hair": -0.5}
EYES = ("eyewhite", "irides", "eyelash")
HAIR = ("back hair", "front hair")
NECK, HIPS = 1.15, 2.6  # heights the head and the body tilt around
HEAD = (0, -0.35, 1.55, 1.8)  # center and radii of the ball the face is bent over
LINKS = (0.0, 0.5, 1.1, 1.7, 2.4)  # how far below its root each hair link of motion.py hangs
GAZE = (0.05, 0.03)  # how far the irises travel
SWAY = (1.2, 2.1)  # back hair starts to swing this far sideways from the face, fully at the second


def smooth(value, start, end):
    t = np.clip((value - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def tag_of(name):
    """'02 irides-l' -> 'irides'."""
    return re.sub(r"^\d+\s+", "", re.sub(r"(-(l|r|\d+))+$", "", name.strip().lower()))


def read_layers(source):
    """Back-to-front list of (tag, RGBA image, blink image or None), all on one canvas."""
    if source.is_dir():
        found = [path for path in sorted(source.glob("*.png")) if not path.stem.endswith("_blink")]
        layers = []
        for path in found:
            closed = path.with_name(f"{path.stem}_blink.png")
            layers.append((tag_of(path.stem), Image.open(path).convert("RGBA"),
                           Image.open(closed).convert("RGBA") if closed.exists() else None))
        return layers
    from psd_tools import PSDImage

    psd = PSDImage.open(source)
    layers = []
    for layer in psd.descendants():
        if layer.is_group() or not layer.width or not layer.height:
            continue
        canvas = Image.new("RGBA", psd.size, (0, 0, 0, 0))
        canvas.paste(layer.topil().convert("RGBA"), layer.offset)
        layers.append((tag_of(layer.name), canvas, None))
    return layers


def find_eyes(layers):
    """Midpoint and distance of the irises, from the separated iris layer(s)."""
    alpha = sum((np.array(image)[..., 3].astype(float) for tag, image, _ in layers if tag == "irides"),
                np.zeros(layers[0][1].size[::-1]))
    labels, count = ndimage.label(alpha > 128)
    if count < 2:
        raise SystemExit("no pair of irises found: pass --eyes MID_X MID_Y DISTANCE")
    sizes = ndimage.sum(alpha, labels, range(1, count + 1))
    (y0, x0), (y1, x1) = ndimage.center_of_mass(alpha, labels, np.argsort(sizes)[-2:] + 1)
    return (x0 + x1) / 2, (y0 + y1) / 2, abs(x1 - x0)


def rotate(x, y, angle, pivot):
    """Displacement of a turn by angle around (0, pivot); positive leans right."""
    c, s = np.cos(angle) - 1, np.sin(angle)
    return x * c - (y - pivot) * s, x * s + (y - pivot) * c


def displacement(tag, x, y, pose, flat, sway=SWAY):
    """How far each point moves in a pose of motion.py, in eye distances (x, y too, from the eyes).

    flat: the face was not separated, so layers next to it must turn exactly as it does.
    """
    head = 1 - smooth(y, 0.85, 1.75)  # fades out over the collar
    # Body: the lean carries everything, breathing lifts the chest first and the head after it.
    dx, dy = rotate(x, y, pose["lean"] * LEAN, HIPS)
    dx = dx + pose["shift"] * SHIFT
    dy = dy - pose["hop"] * HOP
    dy = dy - (0.034 * pose["chest"] * (1 - head) + 0.026 * pose["neck"] * head) * (1 - smooth(y, 1.6, 2.6))
    dx = dx + 0.014 * pose["chest"] * x * np.exp(-((y - 1.9) / 0.6) ** 2)
    # Head: tilt around the neck, far-out hair following less up and down.
    tilt_x, tilt_y = rotate(x, y, pose["tilt"] * TILT, NECK)
    dx = dx + tilt_x * head
    dy = dy + tilt_y * head * np.exp(-(x / 3) ** 2)
    # Turn and nod: the middle of the face is nearest and travels furthest, so the picture
    # squeezes on the far side like a ball turning. Separated layers slide by their depth too.
    ball = np.clip(1 - ((x - HEAD[0]) / HEAD[2]) ** 2 - ((y - HEAD[1]) / HEAD[3]) ** 2, 0, None) ** 2
    near = 0.35 + 0.65 * ball
    if not flat and tag in DEPTH:
        near = near * (0.6 + 0.4 * DEPTH[tag])
    dx = dx + pose["turn"] * TURN * near * head
    dy = dy + pose["nod"] * NOD * near * head
    if tag in ("front hair", "whole"):
        # Bangs trail a little; the pull is centered between crown and brows.
        fringe = np.exp(-(x / 0.95) ** 2 - ((y + 0.62) / 0.3) ** 2)
        dx = dx + 0.6 * pose["hair"][0] * fringe
        dy = dy + 0.25 * pose["bob"] * fringe
    if tag in HAIR or tag == "whole":
        # A cowlick above the crown.
        up = np.clip(-2.0 - y, 0, None)
        dx = dx + (pose["ahoge"][0] + pose["ahoge"][1]) * np.minimum(1.6 * up ** 1.5, 1.2)
        # Its tip already touches the top of the frame, so it bends instead of rising.
        rise = dy + 0.5 * pose["bob"] * smooth(up, 0, 0.6)
        dy = rise - np.minimum(rise, 0) * smooth(up, 0, 0.7)
    if tag in ("back hair", "whole"):
        # Long hair at the sides hangs from the head; every link lags behind the one above.
        down = y + 0.5
        side = smooth(np.abs(x), *sway)
        if tag == "whole":
            # Further down this layer is body, which must not swing. The fade starts well below
            # the cut line (0.1), because a tilt carries the cut line itself up and down.
            side = side * (1 - smooth(y, 0.45, 0.8))
        lag = np.interp(down, LINKS, (0.0, *pose["hair"]))
        dx = dx + lag * side
        dy = dy + (0.6 * pose["bob"] * smooth(down, 0, 1.8) - 0.12 * lag * np.sign(x) * smooth(down, 0, 2)) * side
    return dx, dy


def sample(picture, rows, cols):
    """Read a float picture at the given positions; outside is empty."""
    return cv2.remap(picture, cols.astype(np.float32), rows.astype(np.float32), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def warp(image, dx, dy):
    """Move pixels by (dx, dy), in premultiplied alpha so edges pick up no fringe."""
    a = np.array(image).astype(np.float32)
    a[..., :3] *= a[..., 3:] / 255
    rows, cols = np.mgrid[0:a.shape[0], 0:a.shape[1]].astype(np.float32)
    return sample(a, rows - dy, cols - dx)


def eye_boxes(image, closed):
    """Where the closed-eye picture differs: (soft mask, [(x0, x1, y0, y1), ...])."""
    changed = np.abs(np.array(image).astype(int) - np.array(closed)).max(-1) > 6
    labels, count = ndimage.label(ndimage.binary_closing(changed, iterations=3))
    sizes = ndimage.sum(changed, labels, range(1, count + 1))
    found = ndimage.find_objects(labels)
    boxes = [(found[i][1].start, found[i][1].stop, found[i][0].start, found[i][0].stop)
             for i in np.argsort(sizes)[-2:]]
    solid = ndimage.binary_fill_holes(ndimage.binary_dilation(changed, iterations=2))
    return ndimage.gaussian_filter(solid.astype(np.float32), 1.5), boxes


def draw_eyes(image, closed, mask, boxes, pose, dist):
    """Move the irises inside a flat picture and bring the lids down.

    The open eye is squashed toward its lower lid over the closed picture, which is what the
    lid of a rigged model looks like halfway."""
    lids = pose["open"]
    if lids < 0.12:
        return closed
    opened, shut = np.array(image).astype(np.float32), np.array(closed).astype(np.float32)
    for x0, x1, y0, y1 in boxes:
        pad = 6
        area = np.s_[y0 - pad:y1 + pad, x0 - pad:x1 + pad]
        rows, cols = np.mgrid[area].astype(np.float32)
        lid = y0 + 0.86 * (y1 - y0)
        rows = lid + (rows - lid) / lids
        r = ((cols - (x0 + x1) / 2) / ((x1 - x0) / 2)) ** 2 + ((rows - (y0 + y1) / 2) / ((y1 - y0) / 2)) ** 2
        pull = np.clip(1 - r, 0, None) ** 1.5 * dist
        moved = sample(opened, rows - pose["gaze_y"] * GAZE[1] * pull, cols - pose["gaze_x"] * GAZE[0] * pull)
        if lids > 0.98:
            opened[area] = moved
        else:
            cover = sample(mask, rows, cols)[..., None]
            opened[area] = moved * cover + shut[area] * (1 - cover)
    return Image.fromarray(opened.clip(0, 255).astype(np.uint8))


def render(pose):
    layers, eyes, sway, lids_of = SCENE
    mid_x, mid_y, dist = eyes
    width, height = layers[0][1].size
    rows = np.arange(height, dtype=np.float32)[:, None]
    # The bend is smooth, so it is worked out on every 4th pixel and stretched to full size.
    coarse_y, coarse_x = np.mgrid[0:-(-height // 4), 0:-(-width // 4)].astype(np.float32) * 4 + 1.5
    x, y = (coarse_x - mid_x) / dist, (coarse_y - mid_y) / dist
    stretch = lambda field: cv2.resize(field.astype(np.float32), None, fx=4, fy=4)[:height, :width] * dist
    out = np.zeros((height, width, 4), np.float32)
    whites = None
    flat = any(tag == "whole" for tag, _, _ in layers)
    for (tag, image, closed), lids in zip(layers, lids_of):
        dx, dy = displacement(tag, x, y, pose, flat, sway)
        if tag == "irides":
            dx, dy = dx + pose["gaze_x"] * GAZE[0], dy + pose["gaze_y"] * GAZE[1]
        dx, dy = stretch(dx), stretch(dy)
        if lids:
            image = draw_eyes(image, closed, *lids, pose, dist)
        elif tag in EYES and pose["open"] < 0.98:
            lid = mid_y + 0.13 * dist  # squash toward the lower lid
            squash = max(pose["open"], 0.12)
            dy = dy + rows - (lid + (rows - lid) / squash) if tag == "eyelash" or pose["open"] > 0.12 else dy + 1e6
        moved = warp(image, dx, dy)
        if tag == "eyewhite":
            whites = moved[..., 3] if whites is None else np.maximum(whites, moved[..., 3])
        elif tag == "irides" and whites is not None:
            moved *= whites[..., None] / 255
        out = moved + out * (1 - moved[..., 3:] / 255)
    alpha = np.maximum(out[..., 3:], 1e-3)
    out[..., :3] = np.clip(out[..., :3] * 255 / alpha, 0, 255)
    frame = place(Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)), (mid_x, mid_y), EYE_PX / dist)
    return key_alpha(clean(frame), FADE_ROWS)


def _share(*scene):
    """Give each worker process the pictures once instead of with every frame."""
    global SCENE
    SCENE = scene


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--eyes", type=float, nargs=3, metavar=("MID_X", "MID_Y", "DISTANCE"))
    parser.add_argument("--sway", type=float, nargs=2, default=SWAY, metavar=("START", "FULL"),
                        help="where back hair swings, in eye distances from the face; lower for short hair")
    parser.add_argument("--motion", choices=[*MOTIONS, "all"], default="idle")
    parser.add_argument("--fps", type=int, default=FPS)
    parser.add_argument("--energy", type=float, default=1.0, help="size of the movements, 1 = normal")
    parser.add_argument("--mirror", action="store_true", help="swap left and right in the motion")
    args = parser.parse_args()
    layers = read_layers(args.source)
    if not layers:
        raise SystemExit(f"no layers in {args.source}")
    print("layers, back to front:", ", ".join(tag for tag, _, _ in layers))
    eyes = tuple(args.eyes) if args.eyes else find_eyes(layers)
    # Shrink very large pictures first: anything past 2x the output only costs time.
    ratio = 2 * EYE_PX / eyes[2]
    if ratio < 0.95:
        size = tuple(round(v * ratio) for v in layers[0][1].size)
        fit = lambda image: image and image.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA")
        layers = [(tag, fit(image), fit(blink)) for tag, image, blink in layers]
        eyes = tuple(v * ratio for v in eyes)
    # Rows far below the visible bust only cost time.
    keep = min(layers[0][1].height, round(eyes[1] + 2.6 * eyes[2]))
    crop = lambda image: image and image.crop((0, 0, image.width, keep))
    layers = [(tag, crop(image), crop(closed)) for tag, image, closed in layers]
    lids = [eye_boxes(image, closed) if closed else None for _, image, closed in layers]
    cv2.setNumThreads(1)  # the processes already use every core
    args.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(initializer=_share, initargs=(layers, eyes, tuple(args.sway), lids)) as pool:
        for motion in MOTIONS if args.motion == "all" else [args.motion]:
            frames = list(pool.map(render, simulate(motion, args.fps, args.energy, args.mirror)))
            shown = []
            for i, frame in enumerate(frames):
                frame.save(args.out / f"{motion}_{i:03}.png")
                page = Image.new("RGBA", (W, H), (238, 234, 246, 255))
                page.alpha_composite(frame)
                shown.append(page.convert("RGB"))
            shown[0].save(args.out / f"{motion}.webp", save_all=True, append_images=shown[1:],
                          duration=round(1000 / args.fps), loop=0, quality=90)
            print(f"{motion}: {len(frames)} frames in {args.out}")


if __name__ == "__main__":
    main()
