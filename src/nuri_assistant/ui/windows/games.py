from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import date

from ...games import GameRecord, GameStore
from ...routine import duration_text
from ..theme import ACCENT, BG, FONT, SUBTLE, TEXT, button
from .cards import PAD, CardListWindow, draw_card

WIDTH = 480
CARD_H = 58


class GameWindow(CardListWindow):
    """Play time per game, and a form to add a game the app does not know."""

    def __init__(self, master: tk.Misc, store: GameStore, programs: Callable[[], list[str]]) -> None:
        super().__init__(master, store, "게임 기록", (WIDTH, 540), min_height=360)
        self.programs = programs

        header = self._add_header("게임 기록")
        self.summary = self._add_summary(header)
        button(header, "켜진 프로그램에서 고르기", self._pick, primary=False).pack(side="right")
        self.name_entry, self.program_entry = self._add_form(("게임 이름", 14), ("실행 파일 (예: game.exe)", 22))
        tk.Label(self, text="많이 하는 게임은 저절로 알아봐요. 모르는 게임만 켜 둔 채로 추가해 주세요.",
                 font=(FONT, 9), bg=BG, fg=SUBTLE, anchor="w").pack(fill="x", padx=PAD)
        self.notice = self._add_notice()
        self._add_card_list()

    def _pick(self) -> None:
        names = self.programs()
        if not names:
            self.notice.configure(text="켜진 프로그램을 찾지 못했어요. 실행 파일 이름을 직접 적어 주세요.")
            return
        menu = tk.Menu(self, tearoff=False)
        for name in names:
            menu.add_command(label=name, command=lambda name=name: self._picked(name))
        menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _picked(self, program: str) -> None:
        self.program_entry.event_generate("<FocusIn>")  # clears the hint
        self.program_entry.delete(0, "end")
        self.program_entry.insert(0, program)
        self.name_entry.focus_set()

    def _add(self) -> None:
        try:
            self.store.add_custom(self._value(self.name_entry), self._value(self.program_entry))
        except ValueError as exc:
            self.notice.configure(text=str(exc))
            return
        self.notice.configure(text="")
        self._clear_form(self.name_entry, self.program_entry)
        self.refresh()

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        width = self._clear_canvas()
        records = self.store.records(date.today())
        week = sum(record.week for record in records)
        self.summary.configure(text=f"최근 7일 {duration_text(week)}" if week else "")
        if not records:
            self._draw_empty(width, "아직 기록이 없어요", "게임을 하면 얼마나 했는지 여기에 적어 둘게요.",
                             lambda cx, cy: self.canvas.create_text(cx, cy - 36, text="▶", font=(FONT, 22, "bold"), fill=ACCENT))
            return
        y = 6
        for record in records:
            y = self._card(record, y, width)
        self.canvas.configure(scrollregion=(0, 0, width, y + PAD))

    def _card(self, record: GameRecord, y: int, width: int) -> int:
        canvas = self.canvas
        x1, x2, y2 = PAD, width - PAD, y + CARD_H
        draw_card(canvas, x1, y, x2, y2)
        canvas.create_text(x1 + 18, y + 10, text=record.name, anchor="nw", font=(FONT, 11, "bold"), fill=TEXT)
        times = [f"{label} {duration_text(minutes)}" for label, minutes in
                 (("오늘", record.today), ("최근 7일", record.week), ("모두", record.total)) if minutes]
        detail = " · ".join(times or ["아직 안 했어요"])
        if record.program:
            detail += f"  ({record.program})"
        canvas.create_text(x1 + 18, y2 - 10, text=detail, anchor="sw", font=(FONT, 9), fill=SUBTLE)
        self._delete_button(record.id, x2 - 22, y + CARD_H // 2)
        return y2 + 8
