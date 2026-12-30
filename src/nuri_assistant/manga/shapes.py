"""Geometry of the manga look: gutters, balloon outlines, patterns. Points in, points out."""

from __future__ import annotations

import math
import random

from .kit import Kit

Point = tuple[float, float]
Polygon = list[Point]

LINE_MOTIFS = ("stripe", "slash", "rule")
_STEP = {"dot": 7, "star": 20, "snow": 22, "petal": 21, "diamond": 13}


# ----- panels -----------------------------------------------------------------------------


def edge(kit: Kit, y: float, index: int, x1: float, x2: float, bolt: bool = True) -> Polygon:
    """The gutter line at ``y``, left to right. Neighbouring gutters (``index``) lean opposite ways."""

    lean = kit.slant * 8 * (-1 if index % 2 else 1)
    if kit.bolt and bolt:
        width = x2 - x1
        return [(x1, y + lean), (x1 + width * 0.62, y - lean * 0.35), (x1 + width * 0.58, y + lean * 0.55), (x2, y - lean)]
    return [(x1, y + lean), (x2, y - lean)]


def panel(kit: Kit, top: float, bottom: float, index: int, x1: float, x2: float,
          flat_top: bool = False, flat_bottom: bool = False) -> Polygon:
    """Panel ``index`` of a column; its lower gutter is the upper gutter of panel ``index + 1``."""

    half = kit.gap / 2
    upper = [(x1, top + half), (x2, top + half)] if flat_top else edge(kit, top + half, index, x1, x2)
    lower = [(x1, bottom - half), (x2, bottom - half)] if flat_bottom else edge(kit, bottom - half, index + 1, x1, x2)
    return upper + lower[::-1]


def y_on(line: Polygon, x: float) -> float:
    """Height of a straight gutter at ``x``."""

    (x1, y1), (x2, y2) = line[0], line[-1]
    return y1 + (y2 - y1) * (x - x1) / (x2 - x1)


def split(polygon: Polygon, x: float, lean: float, gap: float) -> tuple[Polygon, Polygon]:
    """Cut a four-cornered panel in two along a leaning line."""

    top, bottom = polygon[:2], polygon[2:][::-1]
    lx1, lx2 = x + lean - gap / 2, x - lean - gap / 2
    rx1, rx2 = lx1 + gap, lx2 + gap
    left = [top[0], (lx1, y_on(top, lx1)), (lx2, y_on(bottom, lx2)), bottom[0]]
    right = [(rx1, y_on(top, rx1)), top[1], bottom[1], (rx2, y_on(bottom, rx2))]
    return left, right


def rounded(points: Polygon, radius: float, steps: int = 6) -> Polygon:
    if radius <= 0:
        return list(points)
    out: Polygon = []
    count = len(points)
    for i, (x, y) in enumerate(points):
        ends = []
        for ox, oy in (points[i - 1], points[(i + 1) % count]):
            length = math.hypot(ox - x, oy - y) or 1
            reach = min(radius, length / 2) / length
            ends.append((x + (ox - x) * reach, y + (oy - y) * reach))
        (ax, ay), (bx, by) = ends
        for step in range(steps + 1):
            t = step / steps
            out.append(((1 - t) ** 2 * ax + 2 * t * (1 - t) * x + t * t * bx, (1 - t) ** 2 * ay + 2 * t * (1 - t) * y + t * t * by))
    return out


# ----- balloons ---------------------------------------------------------------------------


def balloon_size(text_width: float, text_height: float, kind: str) -> tuple[float, float, float]:
    """Width, height and squareness of a balloon whose outline clears a text block."""

    power = (2.6 if kind == "angry" else 3.2) if text_height < 60 else 6.0
    height = text_height + (48 if kind == "angry" else 38 if kind == "joy" else 30)
    inner = height - {"joy": 12, "angry": 24}.get(kind, 0)  # puffs and spikes cut into the box
    room = 1 - (text_height / inner) ** power
    return text_width / room ** (1 / power) + {"angry": 44, "joy": 30, "normal": 14}.get(kind, 22), height, power


def _outline(width: float, height: float, count: int, power: float) -> Polygon:
    """``count`` points spaced evenly along a superellipse around (0, 0)."""

    e, dense = 2 / power, []
    for i in range(361):
        a = i / 360 * math.tau
        c, s = math.cos(a), math.sin(a)
        dense.append((math.copysign(abs(c) ** e, c) * width / 2, math.copysign(abs(s) ** e, s) * height / 2))
    lengths = [0.0]
    for a, b in zip(dense, dense[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
    points, j = [], 0
    for i in range(count):
        target = lengths[-1] * i / count
        while j + 1 < len(lengths) - 1 and lengths[j + 1] < target:
            j += 1
        points.append(dense[j])
    return points


def balloon(x: float, y: float, width: float, height: float, kind: str = "normal", power: float = 3.2) -> Polygon:
    """Outline of a balloon filling the box: smooth, cloudy (joy) or spiky (angry)."""

    cx, cy = x + width / 2, y + height / 2
    if kind == "angry":
        inner = _outline(width - 16, height - 16, 2 * round((width + height) / 26), power)
        reach = (6, 2, 8, 4)
        points = []
        for i, (px, py) in enumerate(inner):
            length = math.hypot(px / width, py / height) or 1
            push = -6 if i % 2 else reach[i // 2 % 4]
            points.append((cx + px + px / width / length * push, cy + py + py / height / length * push))
        return points
    if kind == "joy":
        marks = _outline(width - 12, height - 12, max(round((width + height) / 19), 8), power)
        points = []
        for (ax, ay), (bx, by) in zip(marks, marks[1:] + marks[:1]):
            qx, qy = (ax + bx) / 2 + (by - ay) * 0.5, (ay + by) / 2 - (bx - ax) * 0.5
            for step in range(8):
                t = step / 8
                points.append((cx + (1 - t) ** 2 * ax + 2 * t * (1 - t) * qx + t * t * bx,
                               cy + (1 - t) ** 2 * ay + 2 * t * (1 - t) * qy + t * t * by))
        return points
    return [(cx + px, cy + py) for px, py in _outline(width, height, 96, power)]


def tail(root: Point, tip: Point, half: float = 9, bend: float = 0) -> Polygon:
    """A curved tail from inside the balloon to ``tip``."""

    dx, dy = tip[0] - root[0], tip[1] - root[1]
    length = math.hypot(dx, dy) or 1
    nx, ny = -dy / length * half, dx / length * half
    mx, my = (root[0] + tip[0]) / 2, (root[1] + tip[1]) / 2 + bend
    out: Polygon = []
    for sign in (1, -1):
        side = []
        for step in range(9):
            t = step / 8
            ax, ay = root[0] + nx * sign, root[1] + ny * sign
            qx, qy = mx + nx * sign * 0.5, my + ny * sign * 0.5
            side.append(((1 - t) ** 2 * ax + 2 * t * (1 - t) * qx + t * t * tip[0], (1 - t) ** 2 * ay + 2 * t * (1 - t) * qy + t * t * tip[1]))
        out += side if sign == 1 else side[::-1]
    return out


# ----- patterns ---------------------------------------------------------------------------


def motif(kind: str, x: float, y: float, r: float) -> list[Polygon]:
    if kind == "star":
        points = []
        for i in range(10):
            a, q = i * math.tau / 10 - 1.2, r * (0.45 if i % 2 else 1.05)
            points.append((x + math.cos(a) * q, y + math.sin(a) * q))
        return [points]
    if kind == "diamond":
        return [[(x, y - r), (x + r * 0.7, y), (x, y + r), (x - r * 0.7, y)]]
    if kind == "snow":
        half, out = max(r * 0.14, 0.5), []
        for i in range(3):
            c, s = math.cos(i * math.pi / 3), math.sin(i * math.pi / 3)
            out.append([(x - c * r - s * half, y - s * r + c * half), (x + c * r - s * half, y + s * r + c * half),
                        (x + c * r + s * half, y + s * r - c * half), (x - c * r + s * half, y - s * r - c * half)])
        return out
    if kind == "petal":
        out = []
        for i in range(5):
            a = i * math.tau / 5 + x
            px, py = x + math.cos(a) * r * 0.55, y + math.sin(a) * r * 0.55
            out.append([(px + math.cos(a) * math.cos(b) * r * 0.52 - math.sin(a) * math.sin(b) * r * 0.36,
                         py + math.sin(a) * math.cos(b) * r * 0.52 + math.cos(a) * math.sin(b) * r * 0.36)
                        for b in (k * math.tau / 10 for k in range(10))])
        return out
    return [[(x + math.cos(a) * r * 0.62, y + math.sin(a) * r * 0.62) for a in (k * math.tau / 12 for k in range(12))]]


def pattern(kind: str, x: float, y: float, width: float, height: float) -> list[Polygon]:
    """The assistant's pattern over a box, growing heavier towards the bottom."""

    out: list[Polygon] = []
    if kind == "stripe":
        for i in range(int((width + height) / 9) + 1):
            a = x + i * 9
            out.append([(a, y), (a + 1.2, y), (a - height + 5, y + height), (a - height, y + height)])
    elif kind == "slash":
        rng = random.Random(7)
        for _ in range(int(width / 10)):
            a, long = x + rng.random() * (width + 60), height * (0.5 + rng.random() * 0.7)
            t, b = y + rng.random() * height * 0.6, 2 + rng.random() * 7
            out.append([(a, t), (a + b, t), (a - long * 0.5, t + long)])
    elif kind == "rule":
        for i in range(int(height / 7) + 1):
            t = y + i * 7
            out.append([(x, t), (x + width, t), (x + width, t + 0.6 + i * 7 / height * 2.2), (x, t + 0.6 + i * 7 / height * 2.2)])
    else:
        step = _STEP[kind]
        for row in range(int(height / step) + 2):
            size = step * (0.12 + 0.42 * row * step / height)
            for col in range(int(width / step) + 2):
                out += motif(kind, x + col * step + (row % 2) * step / 2, y + row * step, size)
    return out


def focus_lines(cx: float, cy: float, rx: float, ry: float, count: int = 120, reach: float = 700, even: bool = False) -> list[Polygon]:
    """Speed lines pointing at an empty ellipse."""

    rng, out = random.Random(11), []
    for i in range(count):
        a = i / count * math.tau + (0 if even else rng.random() * 0.05)
        half = 0.03 if even else 0.006 + rng.random() * 0.016
        k = 1 if even else 1 + rng.random() * 0.35
        out.append([(cx + math.cos(a) * rx * k, cy + math.sin(a) * ry * k), (cx + math.cos(a - half) * reach, cy + math.sin(a - half) * reach),
                    (cx + math.cos(a + half) * reach, cy + math.sin(a + half) * reach)])
    return out


def burst(kit: Kit, cx: float, cy: float, width: float, height: float) -> list[Polygon]:
    """Background of a panel that wants attention; the rows of text and buttons stay clear."""

    if kit.motif in ("dot", "slash"):
        return focus_lines(cx, cy, width * 0.43, height * 0.4, 150)
    if kit.motif == "diamond":
        return focus_lines(cx, cy, width * 0.42, height * 0.42, 48, even=True)
    if kit.motif in LINE_MOTIFS:
        return pattern(kit.motif, cx + width * 0.12, cy - height / 2 - 10, width * 0.5, height + 20)
    out: list[Polygon] = []
    for i in range(34):
        a, q = i * 2.4, 0.5 + 0.5 * (i * 7 % 10) / 10
        y = math.sin(a) * height * 0.5 * (0.8 + 0.3 * q)
        if abs(y) > max(height * 0.5 - 14, 26):  # along the top and bottom edges only
            out += motif(kit.motif, cx + math.cos(a) * width * 0.5 * (0.82 + 0.2 * q), cy + y, 4 + q * 6)
    return out
