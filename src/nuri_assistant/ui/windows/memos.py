from __future__ import annotations

import tkinter as tk

from ...memo import Memo, MemoStore
from ..theme import ACCENT, BG, FONT, SUBTLE, TEXT, button, entry
from .cards import PAD, CardListWindow, draw_card


WIDTH = 440
CARD_H = 52


class MemoWindow(CardListWindow):
    """Facts the characters remember about the user, one card each."""

    def __init__(self, master: tk.Misc, store: MemoStore) -> None:
        super().__init__(master, store, "기억 수첩", (WIDTH, 520), min_height=340)

        self.summary = self._add_summary(self._add_header("기억 수첩"))
        form = tk.Frame(self, bg=BG)
        form.pack(fill="x", padx=PAD, pady=(0, 4))
        self.text_entry = entry(form, width=30)
        self.text_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))
        self.text_entry.bind("<Return>", lambda _event: self._add())
        button(form, "추가", self._add).pack(side="left")

        self._add_card_list(pady=(8, 0))

    def _add(self) -> None:
        text = self.text_entry.get().strip()
        if not text:
            return
        self.store.add(text)
        self.text_entry.delete(0, "end")
        self.refresh()

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        width = self._clear_canvas()
        memos = self.store.all()
        self.summary.configure(text=f"{len(memos)}개" if memos else "")
        if not memos:
            self._draw_empty(width, "아직 기억한 게 없어요", "비서에게 \"나 고양이 알레르기 있어\"처럼 말해 보세요.",
                             lambda cx, cy: self.canvas.create_text(cx, cy - 36, text="♥", font=(FONT, 26, "bold"), fill=ACCENT))
            return
        y = 6
        for memo in memos:
            y = self._card(memo, y, width)
        self.canvas.configure(scrollregion=(0, 0, width, y + PAD))

    def _card(self, memo: Memo, y: int, width: int) -> int:
        canvas = self.canvas
        x1, x2, y2 = PAD, width - PAD, y + CARD_H
        draw_card(canvas, x1, y, x2, y2)
        cy = y + CARD_H // 2
        canvas.create_text(x1 + 18, y + 8, text=memo.text, anchor="nw", width=x2 - x1 - 70,
                           font=(FONT, 11, "bold"), fill=TEXT)
        canvas.create_text(x1 + 18, y2 - 8, text=memo.created_at.strftime("%Y-%m-%d"), anchor="sw",
                           font=(FONT, 8), fill=SUBTLE)
        self._delete_button(memo.id, x2 - 22, cy)
        return y2 + 8
