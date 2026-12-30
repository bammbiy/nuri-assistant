"""Smooth manga shapes for Tk: drawn large with Pillow, then shrunk into a PhotoImage.

Tk draws slanted lines without smoothing on Windows. Without Pillow ``available()`` is False
and the callers draw the same outlines as plain canvas polygons.
"""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Iterable
from functools import lru_cache

from ..manga import INK, PAPER
from ..manga.shapes import Polygon
from ..paths import FONTS_DIR

try:  # optional, like everywhere in the app
    from PIL import Image, ImageDraw, ImageFont, ImageTk
except ImportError:
    Image = None

SCALE = 3
HEAD_FILE = FONTS_DIR / "BlackHanSans-Regular.ttf"


def available() -> bool:
    return Image is not None


def rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


class Sheet:
    """A transparent drawing surface; coordinates are canvas pixels, (left, top) is its corner."""

    def __init__(self, left: float, top: float, right: float, bottom: float) -> None:
        self.left, self.top = math.floor(left), math.floor(top)
        self.width, self.height = math.ceil(right) - self.left, math.ceil(bottom) - self.top
        # Transparent paper, not transparent black: shrinking mixes the hidden colour into the edges.
        self.image = Image.new("RGBA", (self.width * SCALE, self.height * SCALE), (*rgb(PAPER), 0))
        self.draw = ImageDraw.Draw(self.image)

    def _px(self, points: Polygon) -> list[tuple[float, float]]:
        return [((x - self.left) * SCALE, (y - self.top) * SCALE) for x, y in points]

    def fill(self, points: Polygon, color: str) -> None:
        self.draw.polygon(self._px(points), fill=(*rgb(color), 255))

    def line(self, points: Polygon, color: str, width: float) -> None:
        """Closed outline, centred on the polygon like a pen line."""

        px = self._px(points)
        self.draw.line([*px, px[0], px[1]], fill=(*rgb(color), 255), width=max(round(width * SCALE), 1), joint="curve")
        r = width * SCALE / 2
        if len(px) < 40 and r >= 2:  # corners of panels; "curve" leaves notches in sharp ones
            for x, y in px:
                self.draw.ellipse((x - r, y - r, x + r, y + r), fill=(*rgb(color), 255))

    def clipped(self, shape: Polygon, other: Sheet) -> None:
        """Lay another sheet of the same size over this one, inside ``shape`` only."""

        mask = Image.new("L", self.image.size, 0)
        ImageDraw.Draw(mask).polygon(self._px(shape), fill=255)
        layer = Image.new("RGBA", self.image.size, (0, 0, 0, 0))
        layer.paste(other.image, (0, 0), mask)
        self.image.alpha_composite(layer)

    def picture(self, image: Image.Image, x: float, y: float) -> None:
        """Paste an RGBA picture already enlarged by SCALE with its corner at (x, y)."""

        layer = Image.new("RGBA", self.image.size, (0, 0, 0, 0))
        layer.paste(image, (round((x - self.left) * SCALE), round((y - self.top) * SCALE)))
        self.image.alpha_composite(layer)

    def photo(self, master: tk.Misc, hard: bool = False) -> ImageTk.PhotoImage:
        """hard: alpha 0/255 only, for the colour-keyed character window on Windows."""

        small = self.image.reduce(SCALE)
        if hard:
            small.putalpha(small.getchannel("A").point(lambda value: 255 if value >= 128 else 0))
        return ImageTk.PhotoImage(small, master=master)


def show(canvas: tk.Canvas, photo: object, x: float, y: float, tags: str | tuple[str, ...] = (), anchor: str = "nw") -> int:
    """Put a picture on a canvas and hold on to it for as long as the item exists.

    Tk shows nothing once Python drops the image."""

    held = canvas.__dict__.setdefault("held_images", {})
    if len(held) > 150:
        alive = set(canvas.find_all())
        for item in [item for item in held if item not in alive]:
            del held[item]
    item = canvas.create_image(x, y, image=photo, anchor=anchor, tags=tags)
    held[item] = photo
    return item


@lru_cache(maxsize=8)
def _head_font(size: int):
    return ImageFont.truetype(str(HEAD_FILE), size)


def lettering(text: str, size: float, fill: str, edge: str, edge_width: float, angle: float) -> Image.Image | None:
    """A hand-lettered sound word (leaning, with a thick outline), not yet shrunk."""

    try:
        font = _head_font(max(round(size * SCALE), 6))
    except OSError:
        return None
    stroke = round(edge_width * SCALE / 2)
    box = font.getbbox(text, stroke_width=stroke)
    w, h = box[2] - box[0] + 8, box[3] - box[1] + 8
    lean = 0.21
    image = Image.new("RGBA", (round(w + h * lean), h), (*rgb(edge), 0))
    ImageDraw.Draw(image).text((4 - box[0], 4 - box[1]), text, font=font, fill=(*rgb(fill), 255),
                               stroke_width=stroke, stroke_fill=(*rgb(edge), 255))
    image = image.transform(image.size, Image.Transform.AFFINE, (1, lean, -h * lean, 0, 1, 0), Image.Resampling.BICUBIC)
    return image.rotate(angle, Image.Resampling.BICUBIC, expand=True)


def slanted_box(master: tk.Misc, width: int, height: int, fill: str, slant: int = 6, line: str = INK) -> ImageTk.PhotoImage:
    sheet = Sheet(0, 0, width, height)
    shape = box_points(1, 1, width - 1, height - 1, slant)
    sheet.fill(shape, fill)
    sheet.line(shape, line, 2)
    return sheet.photo(master)


def box_points(x1: float, y1: float, x2: float, y2: float, slant: float = 6) -> Polygon:
    return [(x1 + slant, y1), (x2, y1), (x2 - slant, y2), (x1, y2)]


def flat(points: Iterable[tuple[float, float]]) -> list[float]:
    return [value for point in points for value in point]
