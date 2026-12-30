"""Draws panels, balloons, faces and sound words in the look of the assistant on duty."""

from __future__ import annotations

import tkinter as tk
from collections import OrderedDict

from ..manga import INK, PAPER, get_kit
from ..manga import shapes
from ..manga.shapes import Polygon
from . import ink
from .ink import Sheet, flat

EYES = (205, 188)  # the point between the eyes in every bust frame
FRAME = (405, 344)
PHOTOS_KEPT = 60
FACES_KEPT = 12  # an enlarged bust takes about 5MB


class Studio:
    """One per assistant. Finished pictures are remembered, since windows redraw on every click."""

    def __init__(self, master: tk.Misc, persona_id: str, art=None, lively: bool = True) -> None:
        self.master, self.persona_id, self.art = master, persona_id, art
        self.kit = get_kit(persona_id)
        self.lively = lively and ink.available()
        self._photos: OrderedDict[tuple, object] = OrderedDict()
        self._faces: OrderedDict[tuple, object] = OrderedDict()

    @property
    def spot(self) -> str:
        return self.kit.spot

    def forget(self) -> None:
        """Free the pictures when a window closes: the app shares the PC with games."""

        self._photos.clear()
        self._faces.clear()

    def _remember(self, key: tuple, make):
        photo = self._photos.get(key)
        if photo is None:
            photo = self._photos[key] = make()
            if len(self._photos) > PHOTOS_KEPT:
                self._photos.popitem(last=False)  # canvases showing it keep their own reference
        else:
            self._photos.move_to_end(key)
        return photo

    def _place(self, canvas: tk.Canvas, photo, x: float, y: float, tags, anchor: str = "nw") -> int:
        return ink.show(canvas, photo, x, y, tags, anchor)

    # ----- faces ------------------------------------------------------------------------

    def face_picture(self, mood: str, scale: float, mono: bool = False, persona_id: str | None = None):
        """The bust at ``scale`` times ink.SCALE as a Pillow picture, or None without art."""

        persona_id = persona_id or self.persona_id
        key = (persona_id, mood, round(scale, 3), mono)
        if key in self._faces:
            self._faces.move_to_end(key)
            return self._faces[key]
        picture = None
        if self.art is not None and ink.available():
            path = self.art.image_path(mood, persona_id, full=False) or self.art.image_path("neutral", persona_id, full=False)
            if path is not None:
                picture = _load(path, scale * ink.SCALE, mono)
        self._faces[key] = picture
        if len(self._faces) > FACES_KEPT:
            self._faces.popitem(last=False)
        return picture

    # ----- panels -----------------------------------------------------------------------

    def panel(self, canvas: tk.Canvas, points: Polygon, fill: str = PAPER, weight: float = 2, decor: tuple = (),
              lace: bool = False, tags: str | tuple[str, ...] = ()) -> None:
        """A panel in the assistant's own frame.

        ``decor`` is drawn inside it, bottom first: ("pattern", x, y, w, h, colour),
        ("burst", cx, cy, w, h, colour), ("focus", cx, cy, rx, ry, colour), ("fill", points, colour),
        ("face", mood, eyes_x, eyes_y, scale). Patterns and faces need Pillow.
        """

        points = [(float(x), float(y)) for x, y in points]
        if not ink.available():
            canvas.create_polygon(*flat(points), fill=fill, outline=INK, width=weight, tags=tags)
            middle = (min(ys := [y for _, y in points]) + max(ys)) / 2
            low, high = max(y for y in ys if y < middle) + 1, min(y for y in ys if y > middle) - 1
            for op in decor:
                if op[0] == "fill" and len(op) == 4:  # flagged as needed for reading, not decoration
                    inside = [(x, min(max(y, low), high)) for x, y in op[1]]
                    canvas.create_polygon(*flat(inside), fill=op[2], outline="", tags=tags)
            return
        # Drawn relative to its own corner, so equal panels further down a list share one picture.
        ox, oy = min(x for x, _ in points), min(y for _, y in points)
        key = ("panel", tuple((round(x - ox, 1), round(y - oy, 1)) for x, y in points), fill, weight, lace,
               tuple(_relative(op, ox, oy) for op in decor))
        photo = self._remember(key, lambda: self._draw_panel(points, fill, weight, decor, lace))
        self._place(canvas, photo, int(ox) - 14, int(oy) - 14, tags)

    def _draw_panel(self, points: Polygon, fill: str, weight: float, decor: tuple, lace: bool):
        kit = self.kit
        xs, ys = [x for x, _ in points], [y for _, y in points]
        size = int(min(xs)) - 14, int(min(ys)) - 14, max(xs) + 14, max(ys) + 14
        sheet = Sheet(*size)
        shape = shapes.rounded(points, kit.radius)
        strong = weight >= 3
        if kit.stickers and strong:
            sheet.fill([(x + 5, y + 5) for x, y in shape], kit.spot)
        sheet.fill(shape, fill)
        if decor:
            inner = Sheet(*size)
            for op in decor:
                self._decorate(inner, op)
            sheet.clipped(shape, inner)
        if not kit.dark:
            sheet.line(shape, INK, (2.5 if strong else 1.5) if kit.thin else weight)
        if kit.ornate:
            x1, x2, y1, y2 = min(xs) + 5, max(xs) - 5, min(ys) + 5, max(ys) - 5
            corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
            sheet.line(corners, kit.spot if fill == INK else INK, 1)
            for x, y in corners:
                diamond = shapes.motif("diamond", x, y, 7)[0]
                sheet.fill(diamond, kit.spot)
                sheet.line(diamond, INK, 1.5)
        if kit.lace and lace:
            low = points[2:][::-1]
            x = points[0][0] + 10
            while x < points[1][0] - 6:
                y = shapes.y_on(low, x)
                scallop = [(x - 8, y), (x - 7, y + 5), (x - 4, y + 8), (x, y + 9), (x + 4, y + 8), (x + 7, y + 5), (x + 8, y)]
                sheet.fill(scallop, PAPER)
                sheet.line(scallop, INK, 1.6)
                sheet.fill(shapes.motif("dot", x, y + 3.5, 3.2)[0], kit.spot)
                x += 16
        if kit.stickers and strong:
            star = shapes.motif("star", points[0][0] + 5, points[0][1] + 5, 11)[0]
            sheet.fill(star, kit.spot)
            sheet.line(star, INK, 2)
        return sheet.photo(self.master)

    def _decorate(self, sheet: Sheet, op: tuple) -> None:
        kind = op[0]
        if kind == "pattern":
            polygons, color = shapes.pattern(self.kit.motif, *op[1:5]), op[5]
        elif kind == "burst":
            polygons, color = shapes.burst(self.kit, *op[1:5]), op[5]
        elif kind == "focus":
            polygons, color = shapes.focus_lines(*op[1:5]), op[5]
        elif kind == "fill":
            polygons, color = [op[1]], op[2]
        else:
            _kind, mood, x, y, scale = op
            picture = self.face_picture(mood, scale)
            if picture is not None:
                sheet.picture(picture, x - EYES[0] * scale, y - EYES[1] * scale)
            return
        for polygon in polygons:
            sheet.fill(polygon, color)

    # ----- balloons and words -------------------------------------------------------------

    def balloon(self, canvas: tk.Canvas, box: tuple[float, float, float, float], kind: str = "normal", power: float = 3.2,
                tip: tuple[float, float] | None = None, halo: bool = False, grow: float = 1.0, bend: float = 6,
                tags: str | tuple[str, ...] = (), hard: bool = False) -> None:
        """A balloon filling ``box`` (x, y, width, height) with its tail at ``tip``.

        halo: a paper edge around it, for the character window. grow: size while popping up."""

        x, y, w, h = box
        body = shapes.balloon(x, y, w, h, kind, power)
        cx, cy = x + w / 2, y + h / 2
        tail: Polygon = []
        if tip is not None and kind != "whisper":
            if abs(tip[1] - cy) > h / 2:  # above or below: leave from near the tip, not from the middle
                root = (cx + (tip[0] - cx) * 0.6, cy + (tip[1] - cy) * 0.25)
                bend = 0
            else:
                root = (cx + (tip[0] - cx) * 0.55, cy + (tip[1] - cy) * 0.55)
            tail = shapes.tail(root, tip, bend=bend)
        if grow != 1.0:
            px, py = tip or (cx, cy)
            body, tail = ([(px + (a - px) * grow, py + (b - py) * grow) for a, b in part] for part in (body, tail))
        parts = [part for part in (body, tail) if part]
        if not ink.available():
            for part in parts:
                canvas.create_polygon(*flat(part), fill=PAPER, outline=INK, width=3, tags=tags)
            for part in parts:
                canvas.create_polygon(*flat(part), fill=PAPER, outline="", tags=tags)
            return
        xs, ys = [a for part in parts for a, _ in part], [b for part in parts for _, b in part]
        left, top = int(min(xs)) - 10, int(min(ys)) - 10

        def make():
            sheet = Sheet(left, top, max(xs) + 12, max(ys) + 12)
            if halo:
                for part in parts:
                    sheet.fill(part, PAPER)
                    sheet.line(part, PAPER, 11)
            if kind == "whisper":
                sheet.fill(body, PAPER)
                for a, b in shapes.balloon(x + 3, y + 3, w - 6, h - 6, kind, power)[::2] if grow == 1.0 else ():
                    sheet.fill(shapes.motif("dot", a, b, 2.2)[0], INK)
                return sheet.photo(self.master, hard)
            for shift in (2.2, 1.1, 0):  # heavier at the lower right, like a pen line
                for part in parts:
                    moved = [(a + shift, b + shift * 1.15) for a, b in part]
                    sheet.fill(moved, INK)
                    sheet.line(moved, INK, 4)
            for part in parts:
                sheet.fill(part, PAPER)
            return sheet.photo(self.master, hard)

        key = ("balloon", round(w), round(h), kind, power, halo, grow, hard, round(x - left, 1), round(y - top, 1),
               tip and (round(tip[0] - x), round(tip[1] - y)))
        self._place(canvas, self._remember(key, make), left, top, tags)

    def word(self, canvas: tk.Canvas, x: float, y: float, text: str, size: float, fill: str | None = None, edge: str = INK,
             width: float = 6, angle: float = 9, tags: str | tuple[str, ...] = ()) -> None:
        """A sound word centred on (x, y). Left out without Pillow: it only decorates."""

        if not ink.available():
            return
        fill = fill or self.spot

        def make():
            big = ink.lettering(text, size, fill, edge, width, angle)
            if big is None:
                return None
            sheet = Sheet(0, 0, big.width / ink.SCALE + 1, big.height / ink.SCALE + 1)
            sheet.picture(big, 0, 0)
            return sheet.photo(self.master)

        photo = self._remember(("word", text, size, fill, edge, width, angle), make)
        if photo is not None:
            self._place(canvas, photo, x, y, tags, anchor="center")


def _relative(op: tuple, ox: float, oy: float) -> tuple:
    """Key of a decoration that is the same wherever the panel sits."""

    if op[0] == "fill":
        return ("fill", tuple((round(x - ox, 1), round(y - oy, 1)) for x, y in op[1]), *op[2:])
    if op[0] == "face":
        return (*op[:2], round(op[2] - ox, 1), round(op[3] - oy, 1), op[4])
    return (op[0], round(op[1] - ox, 1), round(op[2] - oy, 1), *op[3:])


def _load(path, factor: float, mono: bool):
    from PIL import Image, ImageOps

    try:
        picture = Image.open(path).convert("RGBA")
    except (OSError, ValueError):
        return None
    if picture.size != FRAME:  # personal art of another size: fit it into a bust frame
        picture.thumbnail(FRAME, Image.Resampling.LANCZOS)
        frame = Image.new("RGBA", FRAME)
        frame.paste(picture, ((FRAME[0] - picture.width) // 2, FRAME[1] - picture.height))
        picture = frame
    alpha = picture.getchannel("A")
    if mono:  # an inked page: grey, deeper blacks, paper instead of white
        curve = [_ink_curve(value) for value in range(256)]
        grey = ImageOps.grayscale(picture.convert("RGB")).point(curve)
        picture = Image.merge("RGBA", (grey, grey, grey, alpha))
    size = round(FRAME[0] * factor), round(FRAME[1] * factor)
    return picture.resize(size, Image.Resampling.BICUBIC, reducing_gap=2.0)


def _ink_curve(value: int) -> int:
    stops = (0.11, 0.2, 0.5, 0.84, 0.955)
    place = value / 255 * 4
    index = min(int(place), 3)
    return round((stops[index] + (stops[index + 1] - stops[index]) * (place - index)) * 255)


def studio_of(widget: tk.Misc) -> Studio:
    """The studio of the running app; a window opened on its own gets a plain one."""

    app = widget._root()
    studio = getattr(app, "studio", None)
    if studio is None:
        studio = app.studio = Studio(app, "nuri", lively=False)
    return studio
