"""The drawn mouth used while speaking (needs Pillow)."""
from PIL import Image, ImageDraw

ZOOM = 4
INK, INSIDE, TONGUE, TEETH = (112, 48, 58, 255), (150, 56, 72, 255), (236, 132, 140, 255), (255, 250, 248, 255)


def half_size(dist):
    return int(0.45 * dist)


def draw(dist, width, height, form, offset=(0.0, 0.0)):
    """A mouth on a transparent square of 2 * half_size(dist) px, centered there plus offset.

    dist: eye distance in px; width and height in eye distances; form 1 smile .. -1 frown.
    Closed it is one tapered line; open it gets a dark inside, a tongue and upper teeth."""
    w, h = width * dist / 2, height * dist
    pad = half_size(dist)
    cx, cy = pad + offset[0], pad + offset[1]
    ts = [i / 20 - 1 for i in range(41)]
    form = form * min(width / 0.28, 1)  # round vowels stay round
    curve = form * 0.05 * dist * (1 - 0.35 * min(height / 0.2, 1))
    # The jaw drops more than the lip rises. Corners go up in a smile.
    top = [cy - 0.3 * h * (1 - abs(t) ** 2.6) + curve * (1 - 2 * t * t) for t in ts]
    bottom = [y + h * max(1 - abs(t) ** (2.6 + form * 0.6), 0) ** 0.72 for t, y in zip(ts, top)]
    xs = [cx + w * t for t in ts]

    def at(ys, add=0.0):
        return [(x * ZOOM, (y + add) * ZOOM) for x, y in zip(xs, ys)]

    # Transparent ink rather than transparent black, so that no other color bleeds into the edge.
    canvas = Image.new("RGBA", (2 * pad * ZOOM,) * 2, INK[:3] + (0,))
    if h > 0.02 * dist:
        inside = Image.new("L", canvas.size, 0)
        ImageDraw.Draw(inside).polygon(at(top) + at(bottom)[::-1], fill=255)
        fill = Image.new("RGBA", canvas.size, INSIDE)
        pen = ImageDraw.Draw(fill)
        pen.ellipse([(cx - 0.62 * w) * ZOOM, (cy + 0.36 * h + curve) * ZOOM,
                     (cx + 0.62 * w) * ZOOM, (cy + 1.25 * h + curve) * ZOOM], fill=TONGUE)
        if width > 0.2:
            pen.polygon(at(top) + at(top, min(0.24 * h, 0.035 * dist))[::-1], fill=TEETH)
        canvas.paste(fill, (0, 0), inside)
        ImageDraw.Draw(canvas).line(at(bottom), fill=INK, width=max(round(0.013 * dist * ZOOM), 1), joint="curve")
    thick = [0.011 * dist * (0.35 + 0.65 * (1 - t * t)) for t in ts]
    line = [(x * ZOOM, (y - e) * ZOOM) for x, y, e in zip(xs, top, thick)]
    line += [(x * ZOOM, (y + e) * ZOOM) for x, y, e in zip(xs, top, thick)][::-1]
    ImageDraw.Draw(canvas).polygon(line, fill=INK)
    return canvas.resize((2 * pad,) * 2, Image.LANCZOS)
