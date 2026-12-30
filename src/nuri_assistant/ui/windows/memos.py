from __future__ import annotations

import tkinter as tk

from ...memo import Memo, MemoStore
from ..theme import FONT, GREY, INK
from .cards import CardListWindow

WIDTH = 440


class MemoWindow(CardListWindow):
    """Facts the characters remember about the user, one card each."""

    def __init__(self, master: tk.Misc, store: MemoStore) -> None:
        super().__init__(master, store, "기억 수첩", (WIDTH, 520), min_height=340)
        self.text_entry, = self._add_page(("기억할 것 (예: 고양이 알레르기 있음)", 1))

    def _add(self) -> None:
        text = self._value(self.text_entry)
        if not text:
            return
        self.store.add(text)
        self._clear_form(self.text_entry)
        self.refresh()

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        width = self._clear_canvas()
        memos = self.store.all()
        self._set_top(f"{len(memos)}개" if memos else "", "happy")
        if not memos:
            self._draw_empty(width, "아직 기억한 게 없어요", "비서에게 \"나 고양이 알레르기 있어\"처럼 말해 보세요.")
            return
        y: float = self._top_height
        for memo in memos:
            y = self._memo_panel(memo, y, width)
        self._finish(width, y)

    def _memo_panel(self, memo: Memo, y: float, width: int) -> float:
        canvas, font = self.canvas, (FONT, 11, "bold")
        text = canvas.create_text(28, y + 20, text=memo.text, anchor="nw", width=width - 100, font=font, fill=INK)
        height = canvas.bbox(text)[3] - y + 38
        tag, end = self._panel(y, height, width)
        canvas.addtag_withtag(tag, text)
        canvas.tag_raise(text)
        self._text(tag, 28, y + height - 24, memo.created_at.strftime("%Y-%m-%d"), 9, color=GREY)
        self._delete_button(memo.id, width - 34, y + height / 2, tag)
        return end
