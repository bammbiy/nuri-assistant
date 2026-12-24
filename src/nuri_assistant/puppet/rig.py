"""Draws one frame of a 2.5D character from the files of tools/build_puppets.py (needs Pillow).

Two layers, hair and body, are bent over a coarse mesh; Pillow fills the cells. The face on the
body layer is put together first: expression, moving eyes, lids, mouth. The result is
placed like the still frames in assets/characters/<id>/, and like them has alpha 0 or 255 only.
"""
from __future__ import annotations

import json
import math
from collections import OrderedDict
from pathlib import Path

from PIL import Image

from . import mouth
from .bend import GAZE, SWAY, factors, field, move, smooth
from .motion import LAG

ROOM = 24                # rows added above the still frames, so that a hop does not cut the hair off
SIZE = (405, 344 + ROOM)
EYES_AT = (202.5, 187.5 + ROOM)
EYE_PX = 0.767 * 89       # eye distance on the still frames (eye_px in tools/build_frames.py)
CUT = 40                 # empty rows at the bottom: the bust ends in a straight line above them
ALPHA_CUT = 110          # same cut as tools/key_alpha.py
CELL = 12                # mesh cells, px
EYE_CELLS = (8, 12)
HARD = [0] * ALPHA_CUT + [255] * (256 - ALPHA_CUT)
MOUTHS_KEPT = 200        # drawn mouths remembered


def lines(length: int, cell: int) -> list[int]:
    """Mesh lines from 0 to length."""
    count = max(round(length / cell), 1)
    return [round(length * i / count) for i in range(count + 1)]


class Layer:
    """A picture and the mesh cells of the frame it can ever show up in."""

    def __init__(self, picture: Image.Image, tag: str, rig: "Rig") -> None:
        self.picture = picture
        self.rig = rig
        xs, ys = lines(SIZE[0], CELL), lines(SIZE[1] - CUT, CELL)
        solid = picture.getchannel("A")
        near = 0.65 * rig.dist  # nothing moves further than this
        used: dict[tuple[int, int], int] = {}
        self.points, self.cells = [], []

        def point(i: int, j: int) -> int:
            if (i, j) not in used:
                x, y = (xs[i] - EYES_AT[0]) / EYE_PX, (ys[j] - EYES_AT[1]) / EYE_PX
                used[i, j] = len(self.points)
                self.points.append((x, y, field(tag, x, y, True, rig.sway)))
            return used[i, j]

        for j in range(len(ys) - 1):
            for i in range(len(xs) - 1):
                x0, y0 = rig.source(xs[i], ys[j])
                x1, y1 = rig.source(xs[i + 1], ys[j + 1])
                box = (max(int(x0 - near), 0), max(int(y0 - near), 0),
                       min(math.ceil(x1 + near), picture.width), min(math.ceil(y1 + near), picture.height))
                if box[0] < box[2] and box[1] < box[3] and solid.crop(box).getbbox():
                    self.cells.append(((xs[i], ys[j], xs[i + 1], ys[j + 1]),
                                       (point(i, j), point(i, j + 1), point(i + 1, j + 1), point(i + 1, j))))

    def bent(self, picture: Image.Image, numbers: tuple[float, ...]) -> Image.Image:
        """picture: this layer's own, premultiplied (RGBa)."""
        rig = self.rig
        (mid_x, mid_y), dist = rig.mid, rig.dist
        at = []
        for x, y, place in self.points:
            dx, dy = move(place, numbers)
            at.append((mid_x + (x - dx) * dist, mid_y + (y - dy) * dist))
        mesh = [(box, at[a] + at[b] + at[c] + at[d]) for box, (a, b, c, d) in self.cells]
        return picture.transform(SIZE, Image.Transform.MESH, mesh, Image.Resampling.BILINEAR)


class Rig:
    """One character, ready to be drawn in any pose of motion.py."""

    def __init__(self, folder: Path, marks: Path) -> None:
        facts = json.loads((folder / "rig.json").read_text(encoding="utf-8"))
        self.mid, self.dist = tuple(facts["mid"]), facts["dist"]
        self.sway = tuple(facts["sway"] or SWAY)
        self.energy, self.mirror, self.lag = facts["energy"], facts["mirror"], facts["lag"] or LAG
        self.face_box, self.quiet_box = facts["face"], facts["quiet"]
        self.mouths = facts["mouths"]

        def read(name: str) -> Image.Image:
            with Image.open(folder / f"{name}.png") as picture:
                return picture.convert("RGBA")

        self.body, hair = read("body"), read("hair")
        self.faces = {name: self.body.crop(self.face_box) if name == "neutral" else read(f"face_{name}")
                      for name in self.mouths}
        self.quiet = {name: read(f"quiet_{name}") for name in self.mouths}
        self.lids = {name: read(f"lids_{name}") for name in facts["blinking"]}
        self.eyes = [self._eye(box, box == min(facts["eyes"])) for box in facts["eyes"]]
        self.hair_layer, self.body_layer = Layer(hair, "back hair", self), Layer(self.body, "whole", self)
        self.hair = hair.convert("RGBa")
        self._mouths: OrderedDict[tuple, Image.Image] = OrderedDict()
        self._face_key, self._whole = None, None
        with (marks / "marks.json").open(encoding="utf-8") as file:
            self.marks = json.load(file)
        for name, mark in self.marks.items():
            with Image.open(marks / f"{name}.png") as picture:
                mark["picture"] = picture.convert("RGBa")
            mark["field"] = field("mark", *mark["at"])

    def source(self, x: float, y: float) -> tuple[float, float]:
        """A place of the frame on the layer pictures, everything at rest."""
        return (self.mid[0] + (x - EYES_AT[0]) / EYE_PX * self.dist,
                self.mid[1] + (y - EYES_AT[1]) / EYE_PX * self.dist)

    # ----- face -------------------------------------------------------------------------

    def _eye(self, box: list[float], left: bool) -> dict:
        """Mesh over one eye, in px of the face pictures. The outer corner's lashes reach across the side hair."""
        x0, y0, x1, y1 = (v - self.face_box[i % 2] for i, v in enumerate(box))
        pad, corner = 0.05 * self.dist, 0.18 * self.dist
        area = (round(x0 - (corner if left else pad)), round(y0 - pad),
                round(x1 + (pad if left else corner)), round(y1 + pad))
        width, height = area[2] - area[0], area[3] - area[1]
        return dict(box=(x0, y0, x1, y1), area=area,
                    xs=[width * i / EYE_CELLS[0] for i in range(EYE_CELLS[0] + 1)],
                    ys=[height * i / EYE_CELLS[1] for i in range(EYE_CELLS[1] + 1)])

    def _draw_eye(self, face: Image.Image, opened: Image.Image, eye: dict, lids: float, gaze: tuple[float, float]) -> None:
        """Move the iris and bring the lid down: the upper lashes slide over the closed picture and
        hide the top of the iris, the lower half of the eye stays where it is."""
        (x0, y0, x1, y1), area = eye["box"], eye["area"]
        lid = y0 + 0.86 * (y1 - y0)
        upper = lid + (y0 - lid) * lids  # where the top of the eye is now
        rows = []
        for y in eye["ys"]:
            row = area[1] + y
            down = (row - upper) / ((lid - y0) * lids)
            row -= (upper - y0) * (1 - smooth(down, min(0.3 / lids, 0.6), 1))
            line = []
            for x in eye["xs"]:
                col = area[0] + x
                r = ((col - (x0 + x1) / 2) / ((x1 - x0) / 2)) ** 2 + ((row - (y0 + y1) / 2) / ((y1 - y0) / 2)) ** 2
                pull = max(1 - r, 0) ** 1.5 * self.dist
                line.append((col - gaze[0] * GAZE[0] * pull, row - gaze[1] * GAZE[1] * pull))
            rows.append(line)
        xs, ys = [round(v) for v in eye["xs"]], [round(v) for v in eye["ys"]]
        mesh = [((xs[i], ys[j], xs[i + 1], ys[j + 1]),
                 rows[j][i] + rows[j + 1][i] + rows[j + 1][i + 1] + rows[j][i + 1])
                for j in range(len(ys) - 1) for i in range(len(xs) - 1)]
        size = (area[2] - area[0], area[3] - area[1])
        moved = opened.transform(size, Image.Transform.MESH, mesh, Image.Resampling.BILINEAR)
        face.paste(moved.convert("RGB"), area[:2], moved.getchannel("A"))

    def _mouth(self, width: float, height: float, form: float) -> Image.Image:
        key = round(width * 50), round(height * 80), round(form * 8)
        if key in self._mouths:
            self._mouths.move_to_end(key)
            return self._mouths[key]
        drawn = mouth.draw(self.dist, max(key[0] / 50, 0.05), max(key[1] / 80, 0), key[2] / 8)
        self._mouths[key] = drawn
        if len(self._mouths) > MOUTHS_KEPT:
            self._mouths.popitem(last=False)
        return drawn

    def _face(self, name: str, pose: dict) -> Image.Image:
        lids = pose["open"]
        face = self.faces[name].copy()
        closed = self.lids.get(name)
        if closed is not None:
            if lids < 0.98:
                # What is under the open eye: the closed one. Its alpha is not a transparency.
                for eye in self.eyes:
                    face.paste(closed.crop(eye["area"]).convert("RGB"), eye["area"][:2])
            if lids >= 0.12:
                opened = self.faces[name].copy()
                opened.putalpha(closed.getchannel("A"))
                for eye in self.eyes:
                    self._draw_eye(face, opened, eye, min(lids, 1.0), (pose["gaze_x"], pose["gaze_y"]))
            face.putalpha(self.faces[name].getchannel("A"))  # gaps between strands stay open
        speak = smooth(pose["speak"], 0.35, 0.65)  # quick: two mouths must not show at once
        if speak > 0:
            x, y = self.mouths[name]
            left, top = self.quiet_box[0], self.quiet_box[1]
            drawn = self.quiet[name].copy()
            half = mouth.half_size(self.dist)
            spot = (round(self.mid[0] + x * self.dist - left - half), round(self.mid[1] + y * self.dist - top - half))
            layer = Image.new("RGBA", drawn.size)
            layer.paste(self._mouth(pose["width"], pose["height"], pose["form"]), spot)
            drawn.alpha_composite(layer)
            at = (left - self.face_box[0], top - self.face_box[1])
            if speak < 1:
                drawn = Image.blend(face.crop((*at, at[0] + drawn.width, at[1] + drawn.height)), drawn, speak)
            face.paste(drawn, at)
        return face

    def _dressed(self, pose: dict) -> Image.Image:
        """The body layer with its face; the last one is kept, because a calm face lasts many frames."""
        before, after, change = pose["face"]
        steady = round(pose["open"] * 40), round(pose["gaze_x"] * 30), round(pose["gaze_y"] * 20)
        speaking = pose["speak"] > 0.35 and (round(pose["speak"] * 20), round(pose["width"] * 50),
                                             round(pose["height"] * 80), round(pose["form"] * 8))
        key = before, after, round(change, 2), steady, speaking
        if key != self._face_key:
            face = self._face(before if change < 1 else after, pose)
            if 0 < change < 1:
                face = Image.blend(face, self._face(after, pose), change)
            whole = self.body.copy()
            whole.paste(face, self.face_box[:2])
            self._face_key, self._whole = key, whole.convert("RGBa")
        return self._whole

    # ----- frame ------------------------------------------------------------------------

    def _add_mark(self, frame: Image.Image, name: str, age: float, left: float, numbers: tuple[float, ...]) -> None:
        """A comic mark pops in, breathes and shrinks away."""
        mark = self.marks[name]
        pop = min(age / 0.12, 1) * (1 + 0.35 * math.exp(-age / 0.1) * math.sin(age * 18)) * min(left / 0.12, 1)
        size = round(mark["picture"].width * pop * (1 + 0.06 * math.sin(age * 9)))
        if size < 4:
            return
        dx, dy = move(mark["field"], numbers)
        x = EYES_AT[0] + (mark["at"][0] + dx + mark["drift"][0] * age) * EYE_PX
        y = EYES_AT[1] + (mark["at"][1] + dy + mark["drift"][1] * age) * EYE_PX
        small = mark["picture"].resize((size, size), Image.Resampling.BILINEAR).convert("RGBA")
        layer = Image.new("RGBA", frame.size)
        layer.paste(small, (round(x - size / 2), round(y - size / 2)))
        frame.alpha_composite(layer)

    def draw(self, pose: dict) -> Image.Image:
        numbers = factors(pose)
        frame = self.hair_layer.bent(self.hair, numbers).convert("RGBA")
        frame.alpha_composite(self.body_layer.bent(self._dressed(pose), numbers).convert("RGBA"))
        for name, age, left in pose["marks"]:
            self._add_mark(frame, name, age, left, numbers)
        frame.putalpha(frame.getchannel("A").point(HARD))
        return frame
