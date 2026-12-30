from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from ...focus.timer import TimerState
from ..theme import FONT, HEAD, INK, PAPER

TAG = "timer"
WIDTH, HEIGHT = 92, 50


def draw_timer_badge(canvas: tk.Canvas, state: TimerState, head_top: int, right: int, color: str, on_stop: Callable[[], None]) -> None:
    """Inked tag at the character's top-right: 집중 1/4, 24:12 ■ (click to stop)."""

    canvas.delete(TAG)
    if state.phase is None:
        return
    label = "집중" if state.phase == "focus" else "휴식"
    if state.cycles > 1:
        label += f" {min(state.cycle, state.cycles)}/{state.cycles}"
    x, y = right - WIDTH, max(head_top + 6, 10)
    # The wide paper outline keeps the tag readable on a dark wallpaper.
    points = (x, y + 6, right, y, right, y + HEIGHT, x, y + HEIGHT)
    canvas.create_polygon(*points, fill=PAPER, outline=PAPER, width=7, joinstyle="miter", tags=TAG)
    canvas.create_polygon(*points, fill=INK, outline=INK, width=1, tags=TAG)
    canvas.create_text(x + 9, y + 17, text=label, anchor="w", font=(FONT, 9, "bold"), fill=color, tags=TAG)
    canvas.create_text(x + 9, y + 36, text=state.clock, anchor="w", font=(HEAD, 14), fill=PAPER, tags=TAG)
    canvas.create_rectangle(right - 18, y + 31, right - 9, y + 40, fill=color, outline="", tags=TAG)
    canvas.tag_bind(TAG, "<Button-1>", lambda _event: on_stop())
    # Keep the documented z-order: character -> timer -> bubble -> confirm -> chat.
    for overlay in ("bubble", "confirm", "chat"):
        canvas.tag_raise(overlay)
