from __future__ import annotations

import tkinter as tk
from datetime import datetime

from ...schedule import WhenError, parse_when
from ...todo import Todo, TodoStore
from ..theme import ACCENT, CARD, DANGER, FONT, SOFT, SUBTLE, TEXT, TODAY, draw_pill, fit
from .cards import PAD, CardListWindow, draw_card


WIDTH = 440
CARD_H = 56


class TodoWindow(CardListWindow):
    """Open to-dos with due chips (D-3 / 오늘 / 지남), tap the circle to finish one."""

    def __init__(self, master: tk.Misc, store: TodoStore) -> None:
        super().__init__(master, store, "할 일", (WIDTH, 600), min_height=380)

        self.summary = self._add_summary(self._add_header("할 일"))
        self.title_entry, self.due_entry = self._add_form(("할 일", 18), ("기한 (예: 금요일)", 15))
        self.notice = self._add_notice()
        self._add_card_list()

    def _add(self) -> None:
        title, due_text = self._value(self.title_entry), self._value(self.due_entry)
        if not title:
            return
        due, all_day = None, True
        if due_text:
            try:
                when = parse_when(due_text.replace("까지", " "), datetime.now())
            except WhenError as exc:
                self.notice.configure(text=str(exc))
                return
            due, all_day = when.start, when.all_day
        self.store.add(title, due, all_day)
        self.notice.configure(text="")
        self._clear_form(self.title_entry, self.due_entry)
        self.refresh()

    # ----- drawing ----------------------------------------------------------------------

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        canvas, width = self.canvas, self._clear_canvas()
        todos, done = self.store.open(), self.store.recently_done(5)
        today = datetime.now().date()
        overdue = sum(1 for todo in todos if todo.due and todo.due.date() < today)
        self.summary.configure(text=f"{len(todos)}개 남음" + (f" · 기한 지남 {overdue}개" if overdue else ""))
        if not todos and not done:
            self._draw_empty(width, "할 일이 없어요", "위에 적거나 비서에게\n\"보고서 금요일까지 해야 해\"라고 말해 보세요.",
                             self._check_glyph)
            return
        y = 6
        for todo in todos:
            y = self._card(todo, y, width, today)
        if done:
            canvas.create_text(PAD, y + 14, text="최근 완료", anchor="w", font=(FONT, 10, "bold"), fill=SUBTLE)
            y += 30
            for todo in done:
                y = self._card(todo, y, width, today)
        canvas.configure(scrollregion=(0, 0, width, y + PAD))

    def _check_glyph(self, cx: int, cy: int) -> None:
        self.canvas.create_line(cx - 14, cy - 36, cx - 4, cy - 26, cx + 16, cy - 48, fill=ACCENT, width=5,
                                capstyle="round", joinstyle="round")

    def _card(self, todo: Todo, y: int, width: int, today) -> int:
        canvas = self.canvas
        x1, x2, y2 = PAD, width - PAD, y + CARD_H
        draw_card(canvas, x1, y, x2, y2)

        # Check circle
        cx, cy = x1 + 24, y + CARD_H // 2
        tag = f"check_{todo.id}"
        if todo.done:
            canvas.create_oval(cx - 10, cy - 10, cx + 10, cy + 10, fill=TODAY, outline=TODAY, tags=(tag,))
            canvas.create_line(cx - 5, cy, cx - 1, cy + 4, cx + 6, cy - 4, fill="#ffffff", width=2, tags=(tag,))
        else:
            canvas.create_oval(cx - 10, cy - 10, cx + 10, cy + 10, fill=CARD, outline=ACCENT, width=2, tags=(tag, f"{tag}_bg"))
            canvas.tag_bind(tag, "<Enter>", lambda _e: canvas.itemconfigure(f"{tag}_bg", fill=SOFT))
            canvas.tag_bind(tag, "<Leave>", lambda _e: canvas.itemconfigure(f"{tag}_bg", fill=CARD))
        canvas.tag_bind(tag, "<Button-1>", lambda _e: self._toggle(todo))

        title_font = (FONT, 11, "bold") if not todo.done else (FONT, 11, "overstrike")
        canvas.create_text(x1 + 46, y + 19, text=fit(todo.title, title_font, x2 - x1 - 150), anchor="w",
                           font=title_font, fill=SUBTLE if todo.done else TEXT)
        canvas.create_text(x1 + 46, y + 39, text=todo.due_text, anchor="w", font=(FONT, 9), fill=SUBTLE)

        if todo.due and not todo.done:
            label = todo.d_day(today)
            days = (todo.due.date() - today).days
            color = DANGER if days <= 0 else ACCENT if days <= 2 else SUBTLE
            chip = canvas.create_text(0, 0, text=label, font=(FONT, 9, "bold"))
            chip_w = canvas.bbox(chip)[2] - canvas.bbox(chip)[0] + 18
            canvas.delete(chip)
            draw_pill(canvas, x2 - 48 - chip_w, cy - 11, x2 - 48, cy + 11, fill=color, tags=("chip",))
            canvas.create_text(x2 - 48 - chip_w / 2, cy, text=label, font=(FONT, 9, "bold"), fill="#ffffff")
        self._delete_button(todo.id, x2 - 22, cy)
        return y2 + 8

    # ----- interaction --------------------------------------------------------------

    def _toggle(self, todo: Todo) -> None:
        self.store.set_done(todo.id, not todo.done)
        self.after_idle(self.refresh)
