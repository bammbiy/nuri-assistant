"""Turn a layered character picture into looping 2.5D animations (trial tool).

    pip install -r tools/requirements-frames.txt
    python tools/puppet.py nuri.psd out/                      # PSD written by See-through
    python tools/puppet.py layers/ out/ --eyes 452.8 360 125  # folder of same-size PNG layers
    python tools/puppet.py layers/ out/ --motion angry shy    # any names in motion.MOTIONS, or all

Writes out/idle_000.png ... (same size and eye position as the frames of build_frames.py)
and out/idle.webp as a preview. Layers are named after See-through's tags ("back hair", "face",
"irides", ...). In a folder, "00 back hair.png", "01 whole.png" sort from back to front, and
a "whole" layer means everything that was not separated. "whole_blink.png" beside
"whole.png" supplies the closed lids; the open eyes are squashed over it on the way down.
tools/rough_layers.py makes such folders from the character sheets, with a puppet.json that
supplies --eyes and the other options, and with "01 whole@angry.png" etc. for expressions and
"_quiet" versions without a mouth, on which speech is drawn (see tools/faces.py). Layers from a
PSD have neither yet: they move, but keep one expression.

How the character moves over time is in src/nuri_assistant/puppet/ (motion.py, bend.py), shared with
the app; this file is the slow, full-size way to draw it, for previews and for trying PSD layers.
tools/build_puppets.py makes the small files the app itself draws from.
"""
import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

from build_frames import CHARACTERS, EYE_OUT, H, W, clean, place
from faces import MARKS, draw_mark, draw_mouth
from key_alpha import FADE_ROWS, key_alpha

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nuri_assistant.puppet.bend import GAZE, SWAY, factors, field  # noqa: E402
from nuri_assistant.puppet.motion import LAG, MOTIONS, simulate  # noqa: E402

FPS = 30
EYE_PX = CHARACTERS["nuri"]["eye_px"]  # output eye distance, shared by every character

EYES = ("eyewhite", "irides", "eyelash")
FIELDS = {}  # worked out once per process


def smooth(value, start, end):
    t = np.clip((value - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def tag_of(name):
    """'02 irides-l' -> 'irides'."""
    return re.sub(r"^\d+\s+", "", re.sub(r"(-(l|r|\d+))+$", "", name.strip().lower()))


def read_layers(source):
    """Back-to-front list of (tag, RGBA image, blink image or None), all on one canvas."""
    if source.is_dir():
        found = [path for path in sorted(source.glob("*.png")) if not re.search("@|_blink$|_quiet$", path.stem)]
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


def read_faces(source):
    """{expression: (picture, closed eyes or None, without mouth)} for the "whole" layer."""
    faces = {}
    for path in source.glob("*whole*_quiet.png") if source.is_dir() else ():
        stem = path.stem.removesuffix("_quiet")
        closed = path.with_name(f"{stem}_blink.png")
        faces[stem.partition("@")[2] or "neutral"] = tuple(
            Image.open(each).convert("RGBA") if each.exists() else None
            for each in (path.with_name(f"{stem}.png"), closed, path))
    return faces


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


def displacement(tag, x, y, pose, flat, sway=SWAY):
    """How far each point moves in a pose of motion.py, in eye distances (x, y too, from the eyes)."""
    key = (tag, x.shape, float(x.flat[0]), float(y.flat[0]))
    if key not in FIELDS:
        points = [field(tag, float(a), float(b), flat, sway) for a, b in zip(x.flat, y.flat)]
        FIELDS[key] = [np.array([p[i] for p in points], np.float32) for i in range(3)]
    across, down, crown = FIELDS[key]
    numbers = np.array(factors(pose), np.float32)
    dx, dy = across @ numbers, down @ numbers
    return dx.reshape(x.shape), (dy - np.minimum(dy, 0) * crown).reshape(x.shape)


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


def eye_boxes(image, closed, known=None):
    """Where the closed-eye picture differs: (soft mask, [(x0, x1, y0, y1), ...]).

    known: measured boxes from puppet.json, better than those found here (stray lash tips count too)."""
    changed = np.abs(np.array(image).astype(int) - np.array(closed)).max(-1) > 6
    labels, count = ndimage.label(ndimage.binary_closing(changed, iterations=3))
    sizes = ndimage.sum(changed, labels, range(1, count + 1))
    found = ndimage.find_objects(labels)
    boxes = [(found[i][1].start, found[i][1].stop, found[i][0].start, found[i][0].stop)
             for i in np.argsort(sizes)[-2:]]
    if known:
        boxes = [(round(x0 - 3), round(x1 + 3), round(y0 - 0.1 * (y1 - y0)), round(y1 + 0.1 * (y1 - y0)))
                 for x0, x1, y0, y1 in known]
    solid = ndimage.binary_fill_holes(ndimage.binary_dilation(changed, iterations=2))
    return ndimage.gaussian_filter(solid.astype(np.float32), 1.5), boxes


def draw_eyes(image, closed, mask, boxes, pose, dist):
    """Move the irises inside a flat picture and bring the lids down.

    The upper lashes slide down over the closed picture and hide the top of the iris; the lower
    half of the eye stays where it is, as on a rigged model."""
    lids = pose["open"]
    if lids < 0.12:
        return closed
    opened, shut = np.array(image).astype(np.float32), np.array(closed).astype(np.float32)
    for x0, x1, y0, y1 in boxes:
        pad, corner = 6, 22  # the outer corner's lashes reach across the side hair
        left = x0 + x1 < sum(box[0] + box[1] for box in boxes) / len(boxes)
        area = np.s_[y0 - pad:y1 + pad, x0 - (corner if left else pad):x1 + (pad if left else corner)]
        rows, cols = np.mgrid[area].astype(np.float32)
        lid = y0 + 0.86 * (y1 - y0)
        upper = lid + (y0 - lid) * lids  # where the top of the eye is now
        down = (rows - upper) / ((lid - y0) * lids)
        rows = rows - (upper - y0) * (1 - smooth(down, min(0.3 / lids, 0.6), 1))
        r = ((cols - (x0 + x1) / 2) / ((x1 - x0) / 2)) ** 2 + ((rows - (y0 + y1) / 2) / ((y1 - y0) / 2)) ** 2
        pull = np.clip(1 - r, 0, None) ** 1.5 * dist
        moved = sample(opened, rows - pose["gaze_y"] * GAZE[1] * pull, cols - pose["gaze_x"] * GAZE[0] * pull)
        if lids > 0.98:
            opened[area] = moved
        else:
            cover = sample(mask, rows, cols)[..., None]
            opened[area] = moved * cover + shut[area] * (1 - cover)
    return Image.fromarray(opened.clip(0, 255).astype(np.uint8))


def draw_face(expression, faces, mouths, pose, eyes):
    """The whole picture with one expression, its lids and its mouth."""
    mid_x, mid_y, dist = eyes
    picture, closed, quiet, lids = faces[expression]
    out = np.array(draw_eyes(picture, closed, *lids, pose, dist) if closed else picture)
    speak = float(smooth(pose["speak"], 0.35, 0.65))  # quick: two mouths must not show at once
    if speak > 0:
        x, y = mouths[expression]
        area = np.s_[int(mid_y + 0.36 * dist):int(mid_y + 0.95 * dist), int(mid_x - 0.48 * dist):int(mid_x + 0.48 * dist)]
        drawn = draw_mouth(np.array(quiet), (mid_x + x * dist, mid_y + y * dist), dist,
                           max(pose["width"], 0.05), pose["height"], pose["form"])
        out[area] = (out[area] * (1 - speak) + drawn[area] * speak).astype(np.uint8)
    return out


def render(pose):
    layers, eyes, sway, lids_of, faces, mouths = SCENE
    mid_x, mid_y, dist = eyes
    width, height = layers[0][1].size
    rows = np.arange(height, dtype=np.float32)[:, None]
    # The bend is smooth, so it is worked out on every 4th pixel and stretched to full size.
    coarse_y, coarse_x = np.mgrid[0:-(-height // 4), 0:-(-width // 4)].astype(np.float32) * 4 + 1.5
    x, y = (coarse_x - mid_x) / dist, (coarse_y - mid_y) / dist

    def stretch(field):
        return cv2.resize(field.astype(np.float32), None, fx=4, fy=4)[:height, :width] * dist

    out = np.zeros((height, width, 4), np.float32)
    whites = None
    flat = any(tag == "whole" for tag, _, _ in layers)
    for (tag, image, closed), lids in zip(layers, lids_of):
        dx, dy = displacement(tag, x, y, pose, flat, sway)
        if tag == "irides":
            dx, dy = dx + pose["gaze_x"] * GAZE[0], dy + pose["gaze_y"] * GAZE[1]
        dx, dy = stretch(dx), stretch(dy)
        if tag == "whole" and faces:
            before, after, change = pose["face"]
            image = draw_face(before if change < 1 else after, faces, mouths, pose, eyes)
            if 0 < change < 1:
                following = draw_face(after, faces, mouths, pose, eyes)
                image = (image * (1 - change) + following * change).astype(np.uint8)
        elif lids:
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
    frame = clean(frame)
    for name, age, left in pose["marks"]:
        _, (x, y), (drift_x, drift_y) = MARKS[name]
        at = np.array([[x]]), np.array([[y]])
        dx, dy = displacement("mark", *at, pose, flat)
        k = EYE_PX
        spot = (EYE_OUT[0] + (x + dx.item() + drift_x * age) * k, EYE_OUT[1] + (y + dy.item() + drift_y * age) * k)
        frame = draw_mark(frame, name, spot, k, age, left)
    return key_alpha(frame, FADE_ROWS)


def _share(*scene):
    """Give each worker process the pictures once instead of with every frame."""
    global SCENE
    SCENE = scene


def load(source, eyes=None, sway=None):
    """Everything render() needs, and the facts of puppet.json."""
    layers, faces = read_layers(source), read_faces(source)
    if not layers:
        raise SystemExit(f"no layers in {source}")
    facts = source / "puppet.json"
    facts = json.loads(facts.read_text(encoding="utf-8")) if source.is_dir() and facts.exists() else {}
    eyes = tuple(eyes or facts.get("eyes") or find_eyes(layers))
    # Shrink very large pictures first: anything past 2x the output only costs time. Rows far
    # below the visible bust only cost time too.
    ratio = min(2 * EYE_PX / eyes[2], 1)
    ratio = ratio if ratio < 0.95 else 1
    eyes = tuple(v * ratio for v in eyes)
    size = tuple(round(v * ratio) for v in layers[0][1].size)
    keep = min(size[1], round(eyes[1] + 2.6 * eyes[2]))

    def fit(image):
        if image and ratio < 1:
            image = image.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA")
        return image and image.crop((0, 0, size[0], keep))

    known = [[v * ratio for v in box] for box in facts.get("eye_boxes", ())]
    layers = [(tag, fit(image), fit(closed)) for tag, image, closed in layers]
    lids = [eye_boxes(image, closed, known) if closed else None for _, image, closed in layers]
    faces = {name: [fit(image) for image in images] for name, images in faces.items()}
    faces = {name: (image, closed, quiet, eye_boxes(image, closed, known) if closed else None)
             for name, (image, closed, quiet) in faces.items()}
    return (layers, eyes, tuple(sway or facts.get("sway") or SWAY), lids, faces, facts.get("mouths", {})), facts


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--eyes", type=float, nargs=3, metavar=("MID_X", "MID_Y", "DISTANCE"))
    parser.add_argument("--sway", type=float, nargs=2, metavar=("START", "FULL"),
                        help="where back hair swings, in eye distances from the face; lower for short hair")
    parser.add_argument("--motion", nargs="+", choices=[*MOTIONS, "all"], default=["idle"])
    parser.add_argument("--fps", type=int, default=FPS)
    parser.add_argument("--energy", type=float, help="size of the movements, 1 = normal")
    parser.add_argument("--mirror", action="store_true", help="swap left and right in the motion")
    args = parser.parse_args()
    scene, facts = load(args.source, args.eyes, args.sway)
    print("layers, back to front:", ", ".join(tag for tag, _, _ in scene[0]))
    energy = args.energy or facts.get("energy", 1.0)
    lag = facts.get("lag") or LAG
    mirror = args.mirror or facts.get("mirror", False)
    cv2.setNumThreads(1)  # the processes already use every core
    args.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(initializer=_share, initargs=scene) as pool:
        for motion in MOTIONS if "all" in args.motion else args.motion:
            frames = list(pool.map(render, simulate(motion, args.fps, energy, mirror, lag), chunksize=4))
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
