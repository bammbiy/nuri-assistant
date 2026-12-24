"""Make the small layer files the app draws the moving 2.5D characters from.

    pip install -r tools/requirements-frames.txt
    python tools/build_puppets.py all          # or one or more character ids
    python tools/build_puppets.py marks        # only the comic marks

Splits the character sheets with rough_layers.py and writes assets/characters/<id>/puppet/:

    hair.png            hair behind the shoulders
    body.png            everything else, neutral face
    face_<name>.png     the face area with that expression ("neutral" is in body.png)
    lids_<name>.png     the eyes closed; its alpha says where the open eye is drawn over it
    quiet_<name>.png    the mouth area without a mouth, on which speech is drawn
    rig.json            where things are, in px of these pictures, and the character's temperament

assets/marks/ gets the comic marks beside the head. src/nuri_assistant/puppet/rig.py reads all of it.
"""
import argparse
import json
import math
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from build_frames import ASSETS, CHARACTERS
from faces import MARKS, draw_mark
from puppet import eye_boxes, read_faces, read_layers

EYE_PX = CHARACTERS["nuri"]["eye_px"]
RESOLUTION = 1.6  # size of these pictures compared with what is shown: more keeps lines crisp
REACH = (3.6, 3.2, 2.3)  # kept sideways, above and below the eyes, in eye distances
FACE = (-1.05, -0.75, 1.05, 1.05)  # what an expression may change
MOUTH = (-0.48, 0.36, 0.48, 0.95)
MARK_PX = 2 * int(0.75 * EYE_PX)


def pack(name, source, target):
    facts = json.loads((source / "puppet.json").read_text(encoding="utf-8"))
    mid_x, mid_y, dist = facts["eyes"]
    new = EYE_PX * RESOLUTION
    k = new / dist
    pictures = {tag: image for tag, image, _ in read_layers(source)}
    width, height = pictures["whole"].size
    left = min(math.ceil(mid_x * k), round(REACH[0] * new))
    right = min(math.ceil((width - mid_x) * k), round(REACH[0] * new))
    top = min(math.ceil(mid_y * k), round(REACH[1] * new))
    bottom = min(math.ceil((height - mid_y) * k), round(REACH[2] * new))
    pad = 40  # the box below may reach a pixel past the picture

    def fit(image):
        room = Image.new(image.mode, (width + 2 * pad, height + 2 * pad))
        room.paste(image, (pad, pad))
        box = [pad + mid_x - left / k, pad + mid_y - top / k, pad + mid_x + right / k, pad + mid_y + bottom / k]
        if image.mode == "RGBA":
            room = room.convert("RGBa")
        # HAMMING: LANCZOS overshoots, which drew a pale line along the cut between hair and body.
        return room.resize((left + right, top + bottom), Image.HAMMING, box=box).convert(image.mode)

    def area(box):
        return [round(left + box[0] * new), round(top + box[1] * new), round(left + box[2] * new), round(top + box[3] * new)]

    def save(image, stem):
        a = np.array(image)
        if not stem.startswith("lids"):
            a[a[..., 3] == 0] = 0  # colors under empty pixels only cost space
        Image.fromarray(a).save(target / f"{stem}.png", optimize=True)

    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("*.png"):
        old.unlink()
    face, quiet_box = area(FACE), area(MOUTH)
    boxes = None
    save(fit(pictures["back hair"]), "hair")
    body = fit(pictures["whole"])
    save(body, "body")
    blinking = []
    for expression, (picture, closed, quiet) in read_faces(source).items():
        shown = fit(picture)
        if expression != "neutral":
            save(shown.crop(face), f"face_{expression}")
            outside = np.abs(np.array(shown).astype(int) - np.array(body)).max(-1)
            outside[face[1]:face[3], face[0]:face[2]] = 0
            if outside.max() > 24:
                print(f"  {name} {expression}: changes outside the face area ({(outside > 24).sum()} px)")
        save(fit(quiet).crop(quiet_box), f"quiet_{expression}")
        if closed:
            mask, boxes = eye_boxes(picture, closed, facts["eye_boxes"])
            lids = fit(closed)
            lids.putalpha(fit(Image.fromarray((mask * 255).round().astype(np.uint8))))
            save(lids.crop(face), f"lids_{expression}")
            blinking.append(expression)
    rig = dict(size=body.size, mid=(left, top), dist=round(new, 3), face=face, quiet=quiet_box,
               eyes=[[round(v, 2) for v in ((x0 - mid_x) * k + left, (y0 - mid_y) * k + top,
                                            (x1 - mid_x) * k + left, (y1 - mid_y) * k + top)] for x0, x1, y0, y1 in sorted(boxes)],
               blinking=sorted(blinking), mouths=facts["mouths"], sway=facts["sway"], lag=facts["lag"],
               energy=facts["energy"], mirror=facts["mirror"])
    (target / "rig.json").write_text(json.dumps(rig) + "\n", encoding="utf-8")
    size = sum(path.stat().st_size for path in target.iterdir())
    print(f"{name}: {len(list(target.iterdir()))} files, {size / 1024:.0f} KB in {target}")


def pack_marks(target):
    """Each mark at its full size, in the middle of a square; rig.py scales it as it pops up."""
    target.mkdir(parents=True, exist_ok=True)
    for name in MARKS:
        empty = Image.new("RGBA", (MARK_PX, MARK_PX), (0, 0, 0, 0))
        # Long after popping up, at a moment when its breathing is at zero.
        draw_mark(empty, name, (MARK_PX / 2, MARK_PX / 2), EYE_PX, 4 * math.pi / 3, 9).save(target / f"{name}.png", optimize=True)
    places = {name: dict(at=at, drift=drift) for name, (_, at, drift) in MARKS.items()}
    (target / "marks.json").write_text(json.dumps(places) + "\n", encoding="utf-8")


def main():
    from rembg import new_session

    from rough_layers import OUTLINES, split

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="+", choices=[*OUTLINES, "all", "marks"])
    parser.add_argument("--layers", type=Path, help="use (or keep) the layers of rough_layers.py in this folder")
    args = parser.parse_args()
    pack_marks(ASSETS.parent / "marks")
    session = None
    with tempfile.TemporaryDirectory() as temporary:
        for name in OUTLINES if "all" in args.names else [name for name in args.names if name != "marks"]:
            source = (args.layers or Path(temporary)) / name
            if not (source / "puppet.json").exists():
                session = session or new_session("isnet-anime")
                split(name, source, session)
            pack(name, source, ASSETS / name / "puppet")


if __name__ == "__main__":
    main()
