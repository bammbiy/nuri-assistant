"""Shared parts of the windows that draw a scrolling list of cards on a canvas."""

from __future__ import annotations

import tkinter as tk
from typing import Protocol
from collections.abc import Callable

from ..theme import (
    BG, CARD, CARD_LINE, DANGER, FONT, SHADOW, SOFT, SUBTLE, TEXT, button, draw_pill, entry, round_rect,
)

PAD = 20


class _DeletableStore(Protocol):
    def delete(self, item_id: int) -> object: ...


class ScrollCanvasMixin:
    """A canvas that fills the window, scrolls with the wheel and is redrawn by ``refresh``."""

    canvas: tk.Canvas

    def refresh(self) -> None:
        raise NotImplementedError

    def _add_canvas(self, pady: int | tuple[int, int] = 0) -> None:
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True, pady=pady)
        self.canvas.bind("<Configure>", lambda _event: self.refresh())
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(sequence, self._scroll)

    def _scroll(self, event: tk.Event) -> None:
        # X11 sends Button-4/5; Windows and macOS send MouseWheel with a signed delta.
        up = event.num == 4 or getattr(event, "delta", 0) > 0
        self.canvas.yview_scroll(-2 if up else 2, "units")


def draw_card(canvas: tk.Canvas, x1: int, y1: int, x2: int, y2: int, outline: str = CARD_LINE, width: int = 1) -> None:
    round_rect(canvas, x1, y1 + 2, x2, y2 + 2, 12, fill=SHADOW, outline="")
    round_rect(canvas, x1, y1, x2, y2, 12, fill=CARD, outline=outline, width=width)


class CardListWindow(ScrollCanvasMixin, tk.Toplevel):
    """A store shown as cards: header, a one-line form to add an item, and a delete button per card.

    Subclasses build the header and form in ``__init__``, call ``_add_card_list`` last, and draw
    in ``refresh``. Deleting takes two presses.
    """

    # Per-window looks of the delete button.
    DELETE_PILL_HALF = 11
    DELETE_HOVER: str | None = None

    def __init__(self, master: tk.Misc, store: _DeletableStore, title: str, size: tuple[int, int], min_height: int) -> None:
        super().__init__(master)
        self.title(title)
        self.configure(bg=BG)
        self.geometry(f"{size[0]}x{size[1]}")
        self.minsize(size[0], min_height)
        self.attributes("-topmost", True)
        self.store = store
        self.min_width = size[0]
        self._armed: int | None = None  # id of the item whose delete button was pressed once

    # ----- header and form --------------------------------------------------------------

    def _add_header(self, title: str, bottom: int = 8) -> tk.Frame:
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=PAD, pady=(18, bottom))
        tk.Label(header, text=title, font=(FONT, 17, "bold"), bg=BG, fg=TEXT).pack(side="left")
        return header

    def _add_summary(self, header: tk.Frame) -> tk.Label:
        summary = tk.Label(header, font=(FONT, 10), bg=BG, fg=SUBTLE)
        summary.pack(side="left", padx=(10, 0), pady=(6, 0))
        return summary

    def _add_form(self, *fields: tuple[str, int], bottom: int = 4) -> list[tk.Entry]:
        """One row of inputs, given as (hint, width), and the "추가" button. The first input stretches."""

        form = tk.Frame(self, bg=BG)
        form.pack(fill="x", padx=PAD, pady=(0, bottom))
        entries = [entry(form, width=width) for _hint, width in fields]
        for index, (widget, (hint, _width)) in enumerate(zip(entries, fields)):
            self._set_hint(widget, hint)
            if index == 0:
                widget.pack(side="left", fill="x", expand=True, ipady=6)
            else:
                widget.pack(side="left", padx=6, ipady=6)
        button(form, "추가", self._add).pack(side="left")
        return entries

    def _add_notice(self, color: str = DANGER, **options: object) -> tk.Label:
        notice = tk.Label(self, text="", font=(FONT, 9), bg=BG, fg=color, anchor="w", **options)
        notice.pack(fill="x", padx=PAD)
        return notice

    def _set_hint(self, widget: tk.Entry, hint: str) -> None:
        """Gray hint text while the input is empty and not focused."""

        def show(_event=None) -> None:
            if not widget.get():
                widget.insert(0, hint)
                widget.configure(fg=SUBTLE)
                widget.is_hint = True

        def clear(_event=None) -> None:
            if getattr(widget, "is_hint", False):
                widget.delete(0, "end")
                widget.configure(fg=TEXT)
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

    # ----- list -------------------------------------------------------------------------

    def _add_card_list(self, pady: tuple[int, int] = (4, 0)) -> None:
        self._add_canvas(pady)
        self.canvas.bind("<Button-1>", self._disarm, add="+")
        self.bind("<FocusIn>", lambda event: self.refresh() if event.widget is self else None)
        self.bind("<Escape>", lambda _event: self.destroy())

    def _clear_canvas(self) -> int:
        """Start a redraw; returns the width to draw at."""

        self.canvas.delete("all")
        return max(self.canvas.winfo_width(), self.min_width)

    def _draw_empty(self, width: int, title: str, hint: str, glyph: Callable[[int, int], None],
                    offset: int = 40, top: int = 110) -> None:
        """Shown instead of cards: a round badge (``glyph`` draws inside it), a title and what to do."""

        canvas = self.canvas
        cx, cy = width // 2, max(canvas.winfo_height() // 2 - offset, top)
        canvas.create_oval(cx - 34, cy - 70, cx + 34, cy - 2, fill=SOFT, outline="")
        glyph(cx, cy)
        canvas.create_text(cx, cy + 22, text=title, font=(FONT, 12, "bold"), fill=TEXT)
        canvas.create_text(cx, cy + 42, text=hint, anchor="n", font=(FONT, 10), fill=SUBTLE, justify="center")
        canvas.configure(scrollregion=(0, 0, width, canvas.winfo_height()))

    def _delete_button(self, item_id: int, cx: int, cy: int) -> None:
        canvas = self.canvas
        tag = f"delete_{item_id}"
        if self._armed == item_id:
            half = self.DELETE_PILL_HALF
            draw_pill(canvas, cx - 30, cy - half, cx + 12, cy + half, fill=DANGER, tags=(tag,))
            canvas.create_text(cx - 9, cy, text="삭제", font=(FONT, 9, "bold"), fill="#ffffff", tags=(tag,))
        else:
            canvas.create_oval(cx - 11, cy - 11, cx + 11, cy + 11, fill=SOFT, outline="", tags=(tag, f"{tag}_bg"))
            canvas.create_line(cx - 4, cy - 4, cx + 4, cy + 4, fill=SUBTLE, width=2, tags=(tag,))
            canvas.create_line(cx - 4, cy + 4, cx + 4, cy - 4, fill=SUBTLE, width=2, tags=(tag,))
            if self.DELETE_HOVER:
                hover = self.DELETE_HOVER
                canvas.tag_bind(tag, "<Enter>", lambda _e: canvas.itemconfigure(f"{tag}_bg", fill=hover))
                canvas.tag_bind(tag, "<Leave>", lambda _e: canvas.itemconfigure(f"{tag}_bg", fill=SOFT))
        canvas.tag_bind(tag, "<Button-1>", lambda _e: self._delete_clicked(item_id))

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
