"""Split a bust picture into two rough layers (hair behind the shoulders, everything else)
for tools/puppet.py. A stand-in until real layered art (See-through PSD) is available.

    pip install -r tools/requirements-frames.txt
    python tools/rough_layers.py all layers/          # or one or more character ids
    python tools/puppet.py layers/sera out/sera --eyes ...   # exact command is printed

Writes "00 back hair.png", "01 whole.png" and "01 whole_blink.png" per character.
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from rembg import new_session, remove
from scipy import ndimage

from build_frames import ASSETS, CHARACTERS, blink, harden, largest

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
    "sakura": dict(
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
# Background left between strands of light hair, removed the way build_frames.py does for dark hair.
HAZY = ("yuki", "shizuku")
HAZE = dict(floor=60, gain=1.35, haze_lum=95)
REACH = 6     # how far the path may move to find the line, px
LINE = 3      # half thickness of the line, kept with the body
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
    hair = pixels.copy()
    hair[under] = pixels[near_y[under], near_x[under]]
    hair[..., 3] = np.where(behind | under, hair[..., 3], 0)

    def body(picture):
        rest = np.array(picture)
        rest[..., 3] = np.where(behind, 0, rest[..., 3])
        return Image.fromarray(rest)

    scale = dist / config["eye_px"]  # lash width and feather are given in output px
    eyes = [(x0 - ox, x1 - ox, y0 - oy, y1 - oy) for x0, x1, y0, y1 in base["blink"]]
    # Skin around the eyes gives natural lids, but Nuri's pale hair would tint the sample.
    skin = "ring"
    if name == "nuri":
        skin = tuple(int(v) for v in np.array(sheet)[base["skin"][1] - oy, base["skin"][0] - ox]) + (255,)
    closed = blink(image, eyes, skin, base.get("lash", 2.2) * scale, base.get("feather", 1.2) * scale)

    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(hair).save(out / "00 back hair.png")
    body(image).save(out / "01 whole.png")
    body(closed).save(out / "01 whole_blink.png")
    sway = " --sway {} {}".format(*outline["sway"]) if "sway" in outline else ""
    print(f"python tools/puppet.py {out} out/{name} --eyes {mid_x:g} {mid_y:g} {dist:g}{sway}")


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
