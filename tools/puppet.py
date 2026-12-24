"""Turn a layered character picture into a looping 2.5D idle animation (trial tool).

    pip install -r tools/requirements-frames.txt
    python tools/puppet.py nuri.psd out/                      # PSD written by See-through
    python tools/puppet.py layers/ out/ --eyes 452.8 360 125  # folder of same-size PNG layers

Writes out/idle_000.png ... (same size and eye position as the frames of build_frames.py)
and out/preview.webp. Layers are named after See-through's tags ("back hair", "face",
"irides", ...). In a folder, "00 back hair.png", "01 whole.png" sort from back to front, and
a "whole" layer means everything that was not separated. "whole_blink.png" beside
"whole.png" replaces it while the eyes are closed; separated eyes are squashed instead.
tools/rough_layers.py makes such folders from the character sheets.

Every movement repeats a whole number of times per loop, so the last frame meets the first.
"""
import argparse
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from build_frames import CHARACTERS, H, W, clean, place
from key_alpha import FADE_ROWS, key_alpha

FPS = 15
SECONDS = 6
BLINKS = (0.30, 0.80)  # moments in the loop (0..1) when the eyes close
BLINK_FRAMES = 2
EYE_PX = CHARACTERS["nuri"]["eye_px"]  # output eye distance, shared by every character

# Sideways parallax while the head turns: near parts travel further than far ones.
DEPTH = {"front hair": 1.3, "headwear": 1.2, "eyewear": 1.2, "nose": 1.25, "irides": 1.1, "mouth": 1.1,
         "eyewhite": 1.0, "eyelash": 1.0, "eyebrow": 1.0, "face": 0.9, "ears": 0.3, "earwear": 0.4,
         "back hair": -0.5}
EYES = ("eyewhite", "irides", "eyelash")
HAIR = ("back hair", "front hair")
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


def displacement(tag, x, y, t, flat, sway=SWAY):
    """How far each point moves at loop time t, in eye distances (x, y too, from the eyes).

    flat: the face was not separated, so layers next to it must turn exactly as it does.
    """
    wave = lambda cycles, lag=0.0: np.sin(2 * np.pi * cycles * t - lag)
    # Breathing lifts the shoulders; the cut line at the bottom of the bust stays put.
    dy = -0.022 * (1 - wave(2, np.pi / 2)) * (1 - smooth(y, 1.3, 2.35))
    dx = np.zeros_like(x)
    # The head tilts around the neck and turns a little; the pull fades out over the collar.
    head = 1 - smooth(y, 0.95, 1.75)
    angle = np.radians(1.3) * wave(1)
    dx = dx - angle * (y - 1.3) * head
    dy = dy + angle * x * head * np.exp(-(x / 2.5) ** 2)
    turn = 0.055 * wave(1, 0.5)
    if flat:  # bulge the face instead of sliding layers
        dx = dx + turn * np.exp(-(x / 0.85) ** 2 - ((y - 0.1) / 0.95) ** 2)
    elif tag in DEPTH:
        dx = dx + turn * DEPTH[tag] * head
    if tag in HAIR or tag == "whole":
        # Hair above the crown (a cowlick) and long hair at the sides lag behind the head.
        up = np.clip(-2.0 - y, 0, None)
        dx = dx + 0.16 * up ** 1.5 * wave(2, 0.8 + 0.8 * up)
    if tag == "back hair":
        down = np.clip(y - 0.2, 0, None)
        side = smooth(np.abs(x), *sway)
        swing = wave(2, 0.5 + 0.7 * down) + 0.5 * wave(1, 0.9 + 0.7 * down)
        dx = dx + 0.045 * down * side * swing
        dy = dy - 0.012 * down * side * wave(2, 1.2 + 0.7 * down) * np.sign(x)
    return dx, dy


def warp(image, dx, dy):
    """Move pixels by (dx, dy), in premultiplied alpha so edges pick up no fringe."""
    a = np.array(image).astype(np.float32)
    a[..., :3] *= a[..., 3:] / 255
    rows, cols = np.mgrid[0:a.shape[0], 0:a.shape[1]].astype(np.float32)
    where = [rows - dy, cols - dx]
    return np.stack([ndimage.map_coordinates(a[..., c], where, order=1) for c in range(4)], -1)


def render(layers, eyes, t, closed, sway=SWAY):
    mid_x, mid_y, dist = eyes
    width, height = layers[0][1].size
    rows, cols = np.mgrid[0:height, 0:width].astype(np.float32)
    x, y = (cols - mid_x) / dist, (rows - mid_y) / dist
    out = np.zeros((height, width, 4), np.float32)
    whites = None
    flat = any(tag == "whole" for tag, _, _ in layers)
    for tag, image, blink in layers:
        dx, dy = displacement(tag, x, y, t, flat, sway)
        if tag == "irides":
            dx = dx + 0.02 * np.sin(2 * np.pi * t + 0.6)  # the gaze leads the head slightly
        dx, dy = dx * dist, dy * dist
        if closed and blink is not None:
            image = blink
        elif closed and tag in EYES:
            lid = mid_y + 0.13 * dist  # squash toward the lower lid
            dy = dy + rows - (lid + (rows - lid) / 0.12) if tag == "eyelash" else dy + 1e6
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


def _job(args):
    return render(*args)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--eyes", type=float, nargs=3, metavar=("MID_X", "MID_Y", "DISTANCE"))
    parser.add_argument("--sway", type=float, nargs=2, default=SWAY, metavar=("START", "FULL"),
                        help="where back hair swings, in eye distances from the face; lower for short hair")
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
    count = FPS * SECONDS
    starts = [round(moment * count) for moment in BLINKS]
    jobs = [(layers, eyes, i / count, any(s <= i < s + BLINK_FRAMES for s in starts), args.sway) for i in range(count)]
    with ProcessPoolExecutor() as pool:
        frames = list(pool.map(_job, jobs))
    args.out.mkdir(parents=True, exist_ok=True)
    for i, frame in enumerate(frames):
        frame.save(args.out / f"idle_{i:03}.png")
    shown = []
    for frame in frames:
        page = Image.new("RGBA", (W, H), (238, 234, 246, 255))
        page.alpha_composite(frame)
        shown.append(page.convert("RGB"))
    shown[0].save(args.out / "preview.webp", save_all=True, append_images=shown[1:],
                  duration=round(1000 / FPS), loop=0, quality=90)
    print(f"{count} frames in {args.out}")


if __name__ == "__main__":
    main()
