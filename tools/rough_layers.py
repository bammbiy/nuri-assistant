"""Split a bust picture into two rough layers (hair behind the shoulders, everything else)
for tools/puppet.py. A stand-in until real layered art (See-through PSD) is available.

    pip install -r tools/requirements-frames.txt
    python tools/rough_layers.py all layers/          # or one or more character ids
    python tools/puppet.py layers/sera out/sera --motion all

Writes "00 back hair.png", "01 whole.png", its versions with the eyes closed ("_blink") and
without a mouth ("_quiet"), the same three for each expression ("01 whole@angry.png", see
tools/faces.py) and puppet.json with the eye and mouth positions.
"""
import argparse
import json
import warnings
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from rembg import new_session, remove
from scipy import ndimage

from build_frames import ASSETS, CHARACTERS, EXPRESSION_ORDER, harden, largest
from faces import FORM, HANDS_UP, SHUT, draw_mouth, erase_mouth, express

# Outline of the body (shoulder, sleeve, front curls) where hair passes behind it, from the
# neck outward and down, in px of the cropped bust. The path snaps to the dark line nearby.
# snap=False: nothing overlaps, the line only separates. sway: see puppet.py --sway.
OUTLINES = {
    "nuri": dict(
        left=((303, 556), (270, 577), (255, 600), (242, 630), (227, 687)),
        right=((605, 550), (635, 561), (655, 580), (667, 600), (680, 635), (695, 687))),
    "sera": dict(
        left=((275, 567), (250, 577), (215, 600), (202, 630), (192, 680), (189, 715)),
        right=((598, 570), (625, 578), (650, 595), (672, 645), (682, 700))),
    "yuki": dict(
        left=((253, 589), (220, 602), (200, 620), (190, 645), (180, 680), (170, 725)),
        right=((582, 587), (615, 597), (640, 615), (657, 645), (673, 682), (689, 697), (694, 727))),
    "akane": dict(
        left=((277, 567), (260, 572), (210, 585), (197, 610), (187, 655), (176, 700)),
        right=((577, 564), (605, 575), (645, 587), (662, 615), (672, 660), (680, 700))),
    "shizuku": dict(snap=False, sway=(0.8, 1.3),
                    left=((304, 547), (0, 547)), right=((527, 547), (879, 547))),
    # Side ponytail on the right only; the left side is a raised hand.
    "hinata": dict(
        right=((605, 590), (640, 597), (665, 617), (674, 634), (685, 645), (695, 670), (707, 710), (722, 770))),
    "sakura": dict(edge=18, lag=0.15,  # hair ends right on the puffed sleeves
        left=((257, 571), (227, 554), (221, 562), (192, 557), (180, 575), (176, 600), (181, 625), (167, 640),
              (155, 670), (147, 705)),
        right=((593, 580), (610, 565), (632, 556), (637, 562), (667, 558), (679, 580), (680, 600), (676, 625),
               (690, 645), (702, 675), (711, 710))),
    "reika": dict(
        left=((257, 497), (248, 525), (257, 552), (251, 565), (255, 592), (256, 601), (230, 610), (205, 627),
              (192, 650), (182, 680), (174, 710)),
        right=((625, 497), (636, 525), (622, 552), (632, 572), (629, 600), (660, 615), (685, 640), (697, 670),
               (710, 705))),
}
# How lively each one moves (puppet.py --energy), by personality; "mirror" starts to the other side.
MOODS = {"nuri": (1.0, False), "sera": (0.85, True), "yuki": (0.8, False), "akane": (1.1, True),
         "shizuku": (0.65, False), "hinata": (1.25, True), "sakura": (0.95, False), "reika": (0.9, True)}
# Background left between strands of light hair, removed the way build_frames.py does for dark hair.
HAZY = ("yuki", "shizuku")
HAZE = dict(floor=60, gain=1.35, haze_lum=95)
REACH = 6     # how far the path may move to find the line, px
LINE = 3      # half thickness of the line, kept with the body
# How far lids reach above (in eye heights) and beside (px) the eye boxes, to cover the upper
# lashes. Akane's and Shizuku's boxes start below their thick lashes.
LIDS = {"akane": (0.24, 11), "shizuku": (0.24, 9)}
LID = (0.1, 3)
FACE_LID = (0.14, 5)  # expression panels are not measured one by one, so their lids are larger
# Where the side hair begins beside each eye, in px of the cropped bust (left eye, right eye):
# lids stop there, and lash tips drawn across the hair are painted over. Sera's do not reach it.
TEMPLES = {
    "nuri": (((339, 310), (344, 350), (350, 382)), ((566, 310), (566, 340), (563, 365), (555, 392))),
    "yuki": (((294, 300), (294, 330), (296, 355), (299, 370), (303, 383)),
             ((551, 300), (551, 335), (549, 352), (548, 367), (544, 380), (538, 395))),
    "akane": (((312, 310), (312, 330), (314, 350), (317, 365), (322, 380), (325, 387)),
              ((541, 310), (539, 340), (538, 352), (536, 365), (532, 380), (530, 388))),
    "shizuku": (((290, 310), (291, 340), (294, 353), (296, 368), (299, 382)),
                ((540, 310), (539, 340), (538, 355), (536, 368), (533, 382))),
    "hinata": (((312, 310), (313, 340), (315, 355), (318, 370), (321, 387)),
               ((563, 320), (563, 345), (562, 360), (560, 375), (557, 390))),
    "sakura": (((299, 310), (301, 340), (303, 358), (306, 372), (307, 378)),
               ((553, 310), (552, 335), (551, 355), (549, 372), (545, 387))),
    "reika": (((313, 310), (314, 340), (316, 358), (319, 373), (322, 388)),
              ((570, 310), (569, 345), (567, 360), (565, 375), (562, 388))),
}
EDGE = 9      # ... but not this close to the background (wide puffed sleeves need more)
UNDER = 26    # hair continued behind the body, so swaying opens no gap


def snap(points, dark):
    """Follow the darkest continuous line within REACH px of the polyline."""
    path = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        steps = max(1, int(np.hypot(x1 - x0, y1 - y0)))
        path += [(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps) for i in range(steps)]
    path = np.array(path + [points[-1]], float)
    along = np.gradient(ndimage.gaussian_filter1d(path, 6, axis=0, mode="nearest"), axis=0)
    normal = np.stack([-along[:, 1], along[:, 0]], 1) / np.maximum(np.hypot(*along.T), 1e-6)[:, None]
    offsets = np.arange(-REACH, REACH + 1)
    spots = path[:, None] + normal[:, None] * offsets[None, :, None]
    cost = ndimage.map_coordinates(dark, [spots[..., 1], spots[..., 0]], order=1, mode="nearest") + abs(offsets) * 0.5
    jump = abs(offsets[:, None] - offsets[None]) * 12.0
    jump[jump > 12] = 1e6
    total, back = cost[0], []
    for row in cost[1:]:
        options = total[None] + jump
        back.append(options.argmin(1))
        total = options.min(1) + row
    pick = [int(total.argmin())]
    for step in reversed(back):
        pick.append(int(step[pick[-1]]))
    return [tuple(p) for p in spots[np.arange(len(path)), pick[::-1]]]


def inpaint(pixels, mask):
    """Replace the masked pixels with what surrounds them."""
    mask = ndimage.binary_dilation(mask, iterations=1).astype(np.uint8)
    pixels[..., :3] = cv2.inpaint(pixels[..., :3].clip(0, 255).astype(np.uint8), mask, 4, cv2.INPAINT_TELEA)


def close_eyes(image, eyes, skin, lid=LID, temples=None):
    """Closed eyes for a slow blink: lids shaded from the skin around them and one tapered
    lash line in the color of the open lashes, which the lid covers completely.

    build_frames.blink() fills with one color and leaves the upper lashes up; that is fine for
    a two-frame blink of the small frames but shows once the lids are seen moving.
    """
    start = int(min(eye[2] for eye in eyes)) - 80
    if start > 0:  # work on the rows around the eyes only: the rest does not change
        stop = min(image.height, int(max(eye[3] for eye in eyes)) + 80)

        def shift(points):
            return [(x, y - start) for x, y in points]

        band = close_eyes(image.crop((0, start, image.width, stop)),
                          [(x0, x1, y0 - start, y1 - start) for x0, x1, y0, y1 in eyes], skin, lid,
                          temples and [shift(side) for side in temples])
        out = image.copy()
        out.paste(band, (0, start))
        return out
    pixels = np.array(image).astype(float)
    rows, cols = np.mgrid[0:pixels.shape[0], 0:pixels.shape[1]]
    out = pixels.copy()
    middle = sum(eye[0] + eye[1] for eye in eyes) / len(eyes) / 2
    for x0, x1, y0, y1 in eyes:
        cx, half, tall = (x0 + x1) / 2, (x1 - x0) / 2, y1 - y0
        top, bottom = y0 - lid[0] * tall, y1 + 0.1 * tall
        outer = 1 if cx > middle else -1
        reach, face_side = half + lid[1], np.ones(rows.shape)
        if temples:
            points = np.array(temples[int(cx > middle)], float)
            beyond = outer * (cols - np.interp(rows, points[:, 1], points[:, 0]))  # px into the hair
            face_side = np.clip(-beyond - 0.5, 0, 1)
            corner = abs(np.interp((top + bottom) / 2, points[:, 1], points[:, 0]) - cx) + 6
            reach = np.where(outer * (cols - cx) > 0, max(corner, reach), reach)
            # Lash tips across the hair: darker than the rest of their column.
            tips = (beyond > 1.5) & (beyond < 16) & (rows > top - 4) & (rows < bottom + 4)
            light = pixels[..., :3].mean(-1)
            strip = np.where(tips, light, np.nan)
            with np.errstate(all="ignore"), warnings.catch_warnings():
                warnings.simplefilter("ignore")  # columns outside the strip are empty
                tips &= light < np.nanmedian(strip, 0) - 14
            inpaint(out, tips)
            # The hair's outline ran under the lashes: draw it again where they were.
            y = np.arange(int(top) - 4, int(bottom) + 5)
            x = ndimage.gaussian_filter1d(np.interp(y, points[:, 1], points[:, 0]), 5, mode="nearest")
            spots = np.stack([y, np.interp(y, points[:, 1], points[:, 0]).round().astype(int)])
            near = pixels[spots[0][:, None], spots[1][:, None] + np.arange(-2, 3), :3]
            line = np.median(near[np.arange(len(y)), near.mean(-1).argmin(1)], 0)
            outline = 0.95 * np.clip(2.2 - np.abs(cols[y] - x[:, None]), 0, 1)
            outline = outline * np.clip(np.minimum(y - y[0], y[-1] - y) / 4, 0, 1)[:, None]
            redrawn = (y, outline[..., None], line)
        across, down = (cols - cx) / reach, (rows - (top + bottom) / 2) / ((bottom - top) / 2)
        cover = ndimage.gaussian_filter((across ** 2 + np.abs(down) ** 2.4 < 1).astype(float), 1.6)[..., None]
        cover = cover * face_side[..., None]
        below = pixels[int(bottom) + 3:int(bottom) + 8, int(cx - half / 2):int(cx + half / 2), :3].reshape(-1, 3)
        cheek = np.median(below[below.mean(1) > 190], 0) if (below.mean(1) > 190).any() else skin
        depth = np.clip((rows - top) / (bottom - top), 0, 1)[..., None]
        shade = 1 - np.array([0.01, 0.035, 0.03]) * np.exp(-((depth - 0.2) / 0.2) ** 2)  # warm, not gray
        out[..., :3] = out[..., :3] * (1 - cover) + (skin * (1 - depth ** 2) + cheek * depth ** 2) * shade * cover
        # Lash line: along t from the inner to the outer corner, thickest past the middle.
        box = pixels[int(y0) - 4:int(y0 + tall / 3), int(x0):int(x1), :3].reshape(-1, 3)
        dark = np.median(box[box.mean(1) <= np.percentile(box.mean(1), 12)], 0)
        big = Image.new("L", (image.width * 2, 4 * int(tall)), 0)
        t = np.linspace(-1, 1, 60)
        line_x = cx + outer * t * (half - 1)
        line_y = y0 + tall * (0.86 - 0.2 * np.abs(t) ** 2.2 - 0.04 * t)
        thick = 1.0 + 3.0 * np.clip(1 - ((t - 0.25) / 1.3) ** 2, 0, 1)
        above = [(a * 2, (b - w - y0 + tall / 2) * 2) for a, b, w in zip(line_x, line_y, thick)]
        under = [(a * 2, (b + w * 0.35 - y0 + tall / 2) * 2) for a, b, w in zip(line_x, line_y, thick)]
        draw = ImageDraw.Draw(big)
        draw.polygon(above + under[::-1], fill=255)
        for at, reach in ((0.62, 0.13), (0.82, 0.16)):  # two short lashes near the outer corner
            i = int((at + 1) / 2 * 59)
            a, b = line_x[i], line_y[i] - y0 + tall / 2
            draw.polygon([((a - 3) * 2, b * 2), ((a + 3) * 2, b * 2),
                          ((a + outer * reach * 1.3 * half) * 2, (b + reach * tall) * 2)], fill=255)
        # Specks of the open lashes left just outside the lid. Bangs and the crease are larger.
        around = (np.abs(cols - cx) < half + 14) & (rows > top - 14) & (rows < bottom + 8) & (face_side > 0)
        specks, count = ndimage.label((np.abs(out[..., :3] - skin).max(-1) > 45) & around)
        for i in range(1, count + 1):
            blob = specks == i
            if blob.sum() < 60 and (cover[..., 0][ndimage.binary_dilation(blob, iterations=3)] > 0.05).any():
                inpaint(out, blob)
        ink = np.zeros(pixels.shape[:2])
        small = np.array(big.resize((image.width, big.height // 2), Image.LANCZOS)) / 255
        start = int(y0 - tall / 2)
        ink[start:start + small.shape[0]] = small
        ink = ink * face_side
        if temples:
            y, outline, line = redrawn
            out[y, :, :3] = out[y, :, :3] * (1 - outline) + line * outline
        out[..., :3] = out[..., :3] * (1 - ink[..., None]) + dark * ink[..., None]
    out[..., 3] = pixels[..., 3]
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def split(name, out, session):
    config, outline = CHARACTERS[name], OUTLINES[name]
    base = config["base"]
    ox, oy = base["crop"][:2]
    mid_x, mid_y, dist = base["mid"][0] - ox, base["mid"][1] - oy, base["dist"]
    sheet = Image.open(ASSETS / name / base["sheet"]).convert("RGB").crop(base["crop"])
    image = largest(remove(sheet, session=session).convert("RGBA"))
    alpha = config.get("alpha") or (HAZE if name in HAZY else None)
    if alpha:
        image = harden(image, **alpha)
    pixels = np.array(image)
    height, width = pixels.shape[:2]
    luminance = ndimage.gaussian_filter(pixels[..., :3].mean(-1), 0.8)

    region = Image.new("L", image.size, 0)
    line = Image.new("L", image.size, 0)
    top = mid_y + 0.1 * dist  # nothing sways above this
    for side, edge in (("left", 0), ("right", width)):
        if side not in outline:
            continue
        points = outline[side]
        if outline.get("snap", True):
            points = snap(points, luminance)
            ImageDraw.Draw(line).line(points, fill=255, width=2 * LINE + 1, joint="curve")
        (x0, _), (x1, _) = points[0], points[-1]
        ImageDraw.Draw(region).polygon([*points, (x1, height), (edge, height), (edge, top), (x0, top)], fill=255)
    behind = (np.array(region) > 0) & ~(np.array(line) > 0)

    # Hair: its own pixels, continued under the body with the nearest hair color.
    solid = behind & (pixels[..., 3] > 200)
    solid = ndimage.binary_erosion(solid, iterations=2)
    gap, (near_y, near_x) = ndimage.distance_transform_edt(~solid, return_indices=True)
    under = ~behind & (gap < UNDER) & (pixels[..., 3] > 200)
    under[: int(top)] = False
    # Not beside open background: swinging outward, it would peek out past a sleeve.
    under &= ndimage.distance_transform_edt(pixels[..., 3] > 40) > outline.get("edge", EDGE)
    hair = pixels.copy()
    hair[under] = pixels[near_y[under], near_x[under]]
    hair[..., 3] = np.where(behind | under, hair[..., 3], 0)

    def body(picture):
        rest = np.array(picture)
        rest[..., 3] = np.where(behind, 0, rest[..., 3])
        return Image.fromarray(rest)

    eyes = [(x0 - ox, x1 - ox, y0 - oy, y1 - oy) for x0, x1, y0, y1 in base["blink"]]
    # Lids take the calm skin between the eyes, also when the expression blushes there.
    bridge_x, bridge_y = round(mid_x), round(mid_y + 0.05 * dist)
    skin = np.median(pixels[bridge_y - 3:bridge_y + 4, bridge_x - 3:bridge_x + 4, :3].reshape(-1, 3), 0)
    mid = (mid_x, mid_y)

    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(hair).save(out / "00 back hair.png")
    mouths = {}
    for face in ("neutral", *EXPRESSION_ORDER):
        stem = "01 whole" if face == "neutral" else f"01 whole@{face}"
        picture = np.array(image) if face == "neutral" else express(np.array(image), name, face, mid, dist)
        quiet, (mouth_x, mouth_y) = erase_mouth(picture, mid, dist)
        mouths[face] = (round(mouth_x, 3), round(mouth_y, 3))
        if (name, face) in HANDS_UP:
            center = (mid_x + mouth_x * dist, mid_y + mouth_y * dist)
            picture = draw_mouth(quiet, center, dist, 0.2, 0.035, FORM[face])
        body(picture).save(out / f"{stem}.png")
        body(quiet).save(out / f"{stem}_quiet.png")
        if (name, face) not in SHUT:
            lid = LIDS.get(name, LID if face == "neutral" else FACE_LID)
            body(close_eyes(Image.fromarray(picture), eyes, skin, lid, TEMPLES.get(name))).save(out / f"{stem}_blink.png")
    energy, mirror = MOODS[name]
    facts = dict(eyes=(mid_x, mid_y, dist), sway=outline.get("sway"), energy=energy, mirror=mirror, lag=outline.get("lag"),
                 eye_boxes=eyes, mouths=mouths)
    (out / "puppet.json").write_text(json.dumps(facts, indent=1), encoding="utf-8")
    print(f"python tools/puppet.py {out} out/{name} --motion all")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="+", choices=[*OUTLINES, "all"])
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    session = new_session("isnet-anime")
    for name in OUTLINES if "all" in args.names else args.names:
        split(name, args.out / name, session)


if __name__ == "__main__":
    main()
