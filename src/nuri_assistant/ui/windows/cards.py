"""Shared parts of the windows that draw a scrolling page of manga panels on a canvas."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from typing import Protocol
from collections.abc import Callable

from ...manga import shapes
from ...manga.shapes import Polygon
from .. import ink
from ..studio import studio_of
from ..theme import BG, DANGER, FONT, GREY, HEAD, INK, PAPER, button, entry, fit_height


PAD = 20
SIDE = 10  # page margin around the panels
FRAME_MS = 83  # moves are drawn twelve times a second
SLIDE = (1.0, 0.45, 0.12, -0.03, 0.0)  # how far a panel still is from its place while the page opens
SLAM = (2.4, 1.5, 1.0)


class _DeletableStore(Protocol):
    def delete(self, item_id: int) -> object: ...


class ScrollCanvasMixin:
    """A canvas that fills the window, scrolls with the wheel and is redrawn by ``refresh``."""

    canvas: tk.Canvas

    def refresh(self) -> None:
        raise NotImplementedError

    def _add_canvas(self, pady: int | tuple[int, int] = 0, bg: str = BG) -> None:
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True, pady=pady)
        self.canvas.bind("<Configure>", lambda _event: self.refresh())
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(sequence, self._scroll)

    def _scroll(self, event: tk.Event) -> None:
        # X11 sends Button-4/5; Windows and macOS send MouseWheel with a signed delta.
        up = event.num == 4 or getattr(event, "delta", 0) > 0
        self.canvas.yview_scroll(-2 if up else 2, "units")


def draw_card(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int) -> None:
    canvas.create_rectangle(x1, y1, x2, y2, fill=PAPER, outline=INK, width=2)


def clock_text(moment: datetime) -> str:
    half = "오전" if moment.hour < 12 else "오후"
    return f"{half} {moment.hour % 12 or 12}시" + (f" {moment.minute}분" if moment.minute else "")


class CardListWindow(ScrollCanvasMixin, tk.Toplevel):
    """A store shown as a manga page: a top panel with the form, then panels, a delete button per item.

    Subclasses call ``_add_page`` at the end of ``__init__`` and draw their panels in ``refresh``.
    The top panel lies on the same canvas and is moved along when the page scrolls, so that the
    panels slide under its slanted edge. Deleting takes two presses.
    """

    TOP = 128  # y of the gutter below the top panel
    FACE = True  # the assistant looks out of the top panel

    def __init__(self, master: tk.Misc, store: _DeletableStore, title: str, size: tuple[int, int], min_height: int) -> None:
        super().__init__(master)
        self.studio = studio_of(master)
        self.kit = self.studio.kit
        self.page = INK if self.kit.dark else PAPER
        self.title(title)
        self.configure(bg=self.page)
        self.geometry(f"{size[0]}x{fit_height(self, size[1])}")
        self.minsize(size[0], min_height)
        self.attributes("-topmost", True)
        self.store = store
        self.min_width = size[0]
        self._armed: int | None = None  # id of the item whose delete button was pressed once
        self._heading = title
        self._summary = ""
        self._mood = "neutral"
        self._notice = ("", DANGER)
        self._form: list[tuple[tk.Widget, int]] = []
        self._side: tk.Widget | None = None
        self._top_drawn: tuple | None = None
        self._top_at = 0.0  # how far the top panel has been moved to stay in view
        self._opened = self._sliding = False
        self._round = 0

    def destroy(self) -> None:
        self.studio.forget()
        super().destroy()

    # ----- top panel ----------------------------------------------------------------------

    def _add_page(self, *fields: tuple[str, int], heading: str | None = None, side: tuple[str, Callable[[], None]] | None = None) -> list[tk.Entry]:
        """The canvas and its top panel: inputs given as (hint, share of the width), "추가", and a ``side`` button."""

        self._heading = heading or self._heading
        self._add_canvas(bg=self.page)
        self.canvas.bind("<Button-1>", self._disarm, add="+")
        entries = []
        for hint, share in fields:
            widget = entry(self.canvas)
            self._set_hint(widget, hint)
            self._form.append((widget, share))
            entries.append(widget)
        self._add_button = button(self.canvas, "추가", self._add) if fields else None
        if side is not None:
            self._side = button(self.canvas, side[0], side[1], primary=False)
        for widget in (self._add_button, self._side):
            if widget is not None:
                widget.configure(bg=PAPER)  # the page around the panels may be black
        self.bind("<FocusIn>", lambda event: self.refresh() if event.widget is self and not self._sliding else None)
        self.bind("<Escape>", lambda _event: self.destroy())
        return entries

    def _set_top(self, summary: str, mood: str = "neutral") -> None:
        self._summary, self._mood = summary, mood

    def _say(self, text: str, color: str = DANGER) -> None:
        """One line of help or trouble under the form."""

        self._notice = (text, color)
        self.refresh()

    @property
    def _top_height(self) -> int:
        """Gutter below the top panel; the notice makes room for itself."""

        return self.TOP + (self._notice_lines * 17 + 3 if self._notice[0] else 0)

    @property
    def _notice_lines(self) -> int:
        width = max(self.canvas.winfo_width(), self.min_width) - 2 * SIDE - 28
        item = self.canvas.create_text(0, -900, text=self._notice[0], width=width, font=(FONT, 9), anchor="nw")
        x1, y1, x2, y2 = self.canvas.bbox(item)
        self.canvas.delete(item)
        return max(round((y2 - y1) / 15), 1)

    def _draw_top(self, width: int) -> None:
        state = (width, self._summary, self._mood, self._notice)
        if state != self._top_drawn:
            self._top_drawn = state
            self.canvas.delete("top")
            self._top_at = 0.0
            self._paint_top(width, self._top_height)
        self._pin_top()

    def _paint_top(self, width: int, bottom: int) -> None:
        canvas, kit, spot = self.canvas, self.kit, self.studio.spot
        x2 = width - SIDE
        points = shapes.panel(kit, SIDE - kit.gap / 2, bottom, 0, SIDE, x2, flat_top=True)
        # Page colour behind the panel hides what scrolls under it, down to the middle of the gutter.
        cover = shapes.edge(kit, bottom + kit.gap / 2 - 2, 1, 0, width)
        canvas.create_polygon(0, -20, width, -20, *[v for p in cover[::-1] for v in p], fill=self.page, outline="", tags="top")
        decor: tuple = ()
        if self.FACE:
            paper = [(0, 0), (x2 - 160, 0), (x2 - 240, bottom + 20), (0, bottom + 20)] if kit.motif in shapes.LINE_MOTIFS + ("slash",) \
                else [(0, 0), (x2 - 240, 0), (x2 - 240, 62), (0, 62)]
            decor = (("pattern", x2 - 240, SIDE, 240, self.TOP - 6, INK if kit.dark else spot), ("fill", paper, PAPER),
                     ("face", self._mood, x2 - 74, 76, 0.72))
            if self._notice[0]:
                decor += (("fill", [(0, self.TOP - 16), (width, self.TOP - 16), (width, bottom + 20), (0, bottom + 20)], PAPER),)
        self.studio.panel(canvas, points, weight=3, decor=decor, lace=True, tags="top")
        title = canvas.create_text(SIDE + 14, 38, text=self._heading, anchor="w", font=(HEAD, 22), fill=INK, tags="top")
        canvas.create_text(canvas.bbox(title)[2] + 10, 43, text=self._summary, anchor="w", font=(FONT, 9, "bold"), fill=GREY, tags="top")
        if self._side is not None:
            canvas.create_window(x2 - 12, 38, window=self._side, anchor="e", tags="top")
        self._place_form(width, 86)
        if self._notice[0]:
            canvas.create_text(SIDE + 14, self.TOP - 18, text=self._notice[0], width=width - 2 * SIDE - 28, anchor="nw", font=(FONT, 9),
                               fill=self._notice[1], tags="top")

    def _place_form(self, width: int, cy: int) -> None:
        if not self._form:
            return
        left, right = SIDE + 14, width - SIDE - (112 if self.FACE else 12)
        add_width = int(self._add_button.cget("width"))
        room = right - add_width - 4 - left - 6 * (len(self._form) - 1)
        total, x = sum(share for _widget, share in self._form), left
        for widget, share in self._form:
            w = room * share // total
            self.canvas.create_window(x, cy, window=widget, anchor="w", width=w, height=32, tags="top")
            x += w + 6
        self.canvas.create_window(right, cy, window=self._add_button, anchor="e", tags="top")

    def _pin_top(self) -> None:
        at = max(self.canvas.canvasy(0), 0)
        self.canvas.move("top", 0, at - self._top_at)
        self._top_at = at
        self.canvas.tag_raise("top")

    def _scroll(self, event: tk.Event) -> None:
        super()._scroll(event)
        self._pin_top()

    # ----- inputs ---------------------------------------------------------------------------

    def _set_hint(self, widget: tk.Entry, hint: str) -> None:
        """Gray hint text while the input is empty and not focused."""

        def show(_event=None) -> None:
            if not widget.get():
                widget.insert(0, hint)
                widget.configure(fg=GREY)
                widget.is_hint = True

        def clear(_event=None) -> None:
            if getattr(widget, "is_hint", False):
                widget.delete(0, "end")
                widget.configure(fg=INK)
                widget.is_hint = False

        widget.bind("<FocusIn>", clear)
        widget.bind("<FocusOut>", show)
        widget.bind("<Return>", lambda _event: self._add())
        show()

    @staticmethod
    def _value(widget: tk.Entry) -> str:
        return "" if getattr(widget, "is_hint", False) else widget.get().strip()

    def _clear_form(self, *entries: tk.Entry) -> None:
        for widget in entries:
            widget.delete(0, "end")
            widget.event_generate("<FocusOut>")  # brings the hint back
        self.canvas.focus_set()

    def _add(self) -> None:
        raise NotImplementedError

    # ----- page ---------------------------------------------------------------------------

    def _clear_canvas(self) -> int:
        """Start a redraw of everything below the top panel; returns the width to draw at."""

        self.canvas.addtag_all("old")
        self.canvas.dtag("top", "old")
        self.canvas.delete("old")
        self._round += 1
        self._panels = 0
        return max(self.canvas.winfo_width(), self.min_width)

    def _panel_tag(self, index: int) -> str:
        """Everything in one panel shares this tag; it is new on every redraw."""

        return f"r{self._round}p{index}"

    def _panel(self, y: float, height: float, width: int, points: Polygon | None = None, last: bool = False,
               **look: object) -> tuple[str, float]:
        """Draw the next panel down the page. Returns its tag and the y of the next gutter."""

        self._panels += 1
        index = self._panels
        if points is None:
            points = shapes.panel(self.kit, y, y + height, index, SIDE, width - SIDE, flat_bottom=last)
        tag = self._panel_tag(index)
        self.studio.panel(self.canvas, points, tags=tag, **look)
        return tag, y + height

    def _finish(self, width: int, bottom: float) -> None:
        """End of a redraw: scroll range, top panel, and the panels sliding in the first time."""

        self.canvas.configure(scrollregion=(0, 0, width, max(bottom + SIDE, 1)))
        self._draw_top(width)
        if not self._opened and self.canvas.winfo_width() > 1:
            self._opened = True
            if self.studio.lively:
                self._sliding = True
                for index in range(1, self._panels + 1):
                    self.canvas.move(self._panel_tag(index), self._slide_from(index, width), 0)
                self._slide(0, width, self._round)

    @staticmethod
    def _slide_from(index: int, width: int) -> int:
        return -width if index % 2 else width

    def _slide(self, step: int, width: int, round_: int) -> None:
        if not self.winfo_exists():
            return
        busy = False
        for index in range(1, self._panels + 1):
            at = step - index  # one panel after the other
            if at < 0:
                busy = True
            elif at + 1 < len(SLIDE) and round_ == self._round:
                busy = True
                self.canvas.move(self._panel_tag(index), self._slide_from(index, width) * (SLIDE[at + 1] - SLIDE[at]), 0)
        if busy and round_ == self._round:
            self.after(FRAME_MS, self._slide, step + 1, width, round_)
        else:
            self._sliding = False

    def _slam(self, x: float, y: float, text: str, size: float, step: int = 0, round_: int | None = None, **look: object) -> None:
        """A sound word stamped onto the page: big first, then in its place."""

        if not self.winfo_exists() or round_ not in (None, self._round):
            return
        self.canvas.delete("slam")
        last = step == len(SLAM) - 1 or not self.studio.lively
        self.studio.word(self.canvas, x, y, text, size * (1 if last else SLAM[step]), tags="slam", **look)
        self.canvas.tag_raise("top")
        if not last:
            self.after(FRAME_MS, lambda: self._slam(x, y, text, size, step + 1, self._round if round_ is None else round_, **look))

    def _text(self, tag: str, x: float, y: float, text: str, size: int = 10, bold: bool = False, color: str = INK, head: bool = False,
              anchor: str = "w", **options: object) -> int:
        font = (HEAD, size) if head else (FONT, size, "bold") if bold else (FONT, size)
        return self.canvas.create_text(x, y, text=text, anchor=anchor, font=font, fill=color, tags=tag, **options)

    def _draw_empty(self, width: int, title: str, hint: str) -> None:
        """Shown instead of panels: her face, a title and what to do."""

        self._set_top(self._summary, "happy")
        height = max(self.canvas.winfo_height() - self._top_height - 4, 200)
        y = self._top_height
        tag, bottom = self._panel(y, height, width, last=True, weight=3, decor=(
            ("pattern", 0, y + height / 2, width, height / 2, "#dcdadd"),
            ("face", "happy", width / 2, y + height - 100, 0.95)))
        self._text(tag, width / 2, y + 40, title, 15, head=True, anchor="center")
        self._text(tag, width / 2, y + 62, hint, 10, color=GREY, anchor="n", justify="center")
        self._finish(width, bottom)

    def _action(self, tag: str, name: str, x: float, y: float, text: str, command: Callable[[], None], fill: str) -> None:
        """A small leaning button on the page (real widgets would show through the top panel)."""

        canvas, width, height = self.canvas, 70, 26
        if ink.available():
            ink.show(canvas, ink.slanted_box(canvas, width, height, fill, 5), x, y, (tag, name))
        else:
            canvas.create_polygon(*ink.flat(ink.box_points(x, y, x + width, y + height, 5)), fill=fill, outline=INK, width=2, tags=(tag, name))
        canvas.create_text(x + width / 2, y + height / 2, text=text, font=(FONT, 9, "bold"), fill=INK, tags=(tag, name))
        canvas.tag_bind(name, "<Button-1>", lambda _event: command())
        canvas.tag_bind(name, "<Enter>", lambda _event: canvas.configure(cursor="hand2"))
        canvas.tag_bind(name, "<Leave>", lambda _event: canvas.configure(cursor=""))

    def _delete_button(self, item_id: int, cx: float, cy: float, tag: str, on_ink: bool = False, back: str | None = None) -> None:
        canvas = self.canvas
        line, paper = (PAPER, INK) if on_ink else (INK, PAPER)
        name = f"delete_{item_id}"
        tags = (tag, name)
        if self._armed == item_id:
            canvas.create_rectangle(cx - 30, cy - 12, cx + 10, cy + 12, fill=line, outline="", tags=tags)
            canvas.create_text(cx - 10, cy, text="삭제", font=(FONT, 9, "bold"), fill=paper, tags=tags)
        else:
            canvas.create_rectangle(cx - 10, cy - 10, cx + 10, cy + 10, fill=back or paper, outline="", tags=tags)
            for sign in (1, -1):
                canvas.create_line(cx - 4, cy - 4 * sign, cx + 5, cy + 5 * sign, fill=line if on_ink else GREY, width=2, tags=(*tags, f"{name}_x"))
            canvas.tag_bind(name, "<Enter>", lambda _event: canvas.itemconfigure(f"{name}_x", fill=line, width=3))
            canvas.tag_bind(name, "<Leave>", lambda _event: canvas.itemconfigure(f"{name}_x", fill=line if on_ink else GREY, width=2))
        canvas.tag_bind(name, "<Button-1>", lambda _event: self._delete_clicked(item_id))

    def _delete_clicked(self, item_id: int) -> str:
        # First click arms the button ("삭제"), second click deletes.
        if self._armed == item_id:
            self.store.delete(item_id)
            self._armed = None
        else:
            self._armed = item_id
        self.after_idle(self.refresh)
        return "break"

    def _disarm(self, _event: tk.Event) -> None:
        # Any click outside a delete button cancels a half-done delete.
        current = self.canvas.find_withtag("current")
        tags = self.canvas.gettags(current[0]) if current else ()
        if self._armed is not None and not any(tag.startswith("delete_") for tag in tags):
            self._armed = None
            self.refresh()
