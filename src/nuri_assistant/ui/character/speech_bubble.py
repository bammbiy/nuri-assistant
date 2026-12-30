from __future__ import annotations

import tkinter as tk

from ...manga.kit import balloon_kind
from ...manga.shapes import balloon_size
from ..studio import Studio
from ..theme import FONT, INK

TAG = "bubble"
BUBBLE_FONT = (FONT, 11, "bold")
# Long text is trimmed until the bubble's top stays below this y.
MIN_TOP = 8
TAIL = 24  # px between the balloon and the head
CENTRED_LINES = 3  # longer text reads better from the left
# A new line pops up in three drawings, twelve a second.
POP = (0.55, 1.06, 1.0)
POP_MS = 80


class SpeechBubble:
    """Manga balloon above the character's head; its outline follows the expression.

    A bubble may carry a link (price alerts); the owner opens take_link() when it is clicked.
    Showing different text drops the link.
    """

    def __init__(self, canvas: tk.Canvas, width: int, studio: Studio) -> None:
        self.canvas = canvas
        self.width = width
        self.studio = studio
        self.text = ""
        self.link = ""
        self.latest = False  # a text that is too long keeps its end (chat replies) instead of its start
        self._pop_id: str | None = None

    def take_link(self) -> str:
        link, self.link = self.link, ""
        return link

    def hide(self) -> None:
        if self._pop_id is not None:
            self.canvas.after_cancel(self._pop_id)
            self._pop_id = None
        self.canvas.delete(TAG)

    def show(self, text: str, head_top: int, expression: str = "neutral", pop: bool = False) -> None:
        self.hide()
        if text != self.text:
            self.link = ""
        self.text = text
        if not text:
            return
        if pop and self.studio.lively:
            self._step(0, head_top, expression)
        else:
            self._draw(head_top, expression, 1.0)

    def _step(self, index: int, head_top: int, expression: str) -> None:
        self._pop_id = None
        self.canvas.delete(TAG)
        self._draw(head_top, expression, POP[index])
        if index + 1 < len(POP):
            self._pop_id = self.canvas.after(POP_MS, self._step, index + 1, head_top, expression)

    def _draw(self, head_top: int, expression: str, grow: float) -> None:
        canvas, kind = self.canvas, balloon_kind(expression)
        cx, bottom = self.width // 2, head_top - TAIL
        item = canvas.create_text(cx, 0, text=self.text, width=self.width - (130 if kind == "angry" else 104), anchor="n", font=BUBBLE_FONT, fill=INK, tags=TAG)

        def measure() -> tuple[float, float, float]:
            x1, y1, x2, y2 = canvas.bbox(item)
            return balloon_size(x2 - x1, y2 - y1, kind)

        # Chat replies keep their latest part (the full text is in the chat log), the app's own lines
        # such as the briefing keep the start.
        shown = self.text
        while measure()[1] > bottom - MIN_TOP and len(shown) > 20:
            cut = max(len(shown) // 10, 1)
            shown = shown[cut:] if self.latest else shown[:-cut]
            canvas.itemconfigure(item, text="…" + shown.lstrip() if self.latest else shown.rstrip() + "…")
        x1, y1, x2, y2 = canvas.bbox(item)
        line = canvas.tk.call("font", "metrics", BUBBLE_FONT, "-linespace")
        canvas.itemconfigure(item, justify="center" if (y2 - y1) / line < CENTRED_LINES + 0.5 else "left")
        w, h, power = measure()
        w = min(max(w, 110), self.width - 14)
        canvas.coords(item, cx, bottom - h / 2 - (y2 - y1) / 2)
        self.studio.balloon(canvas, (cx - w / 2, bottom - h, w, h), kind, power, tip=(cx + 12, head_top + 1), halo=True,
                            grow=grow, tags=TAG, hard=self._hard)
        if grow < 1:
            canvas.delete(item)
        else:
            canvas.tag_raise(item)

    @property
    def _hard(self) -> bool:
        return bool(self.studio.art and self.studio.art.hard_edges)
