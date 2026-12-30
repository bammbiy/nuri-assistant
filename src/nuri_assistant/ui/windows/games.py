from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import date

from ...games import GameRecord, GameStore
from ...routine import duration_text
from ..theme import FONT, GREY, fit
from .cards import CardListWindow

WIDTH = 480
PANEL_H = 78
HELP = "많이 하는 게임은 저절로 알아봐요. 모르는 게임만 켜 둔 채로 추가해 주세요."


class GameWindow(CardListWindow):
    """Play time per game, and a form to add a game the app does not know."""

    FACE = False

    def __init__(self, master: tk.Misc, store: GameStore, programs: Callable[[], list[str]]) -> None:
        super().__init__(master, store, "게임 기록", (WIDTH, 540), min_height=360)
        self.programs = programs
        self._notice = (HELP, GREY)
        self.name_entry, self.program_entry = self._add_page(("게임 이름", 10), ("실행 파일 (예: game.exe)", 15),
                                                             side=("켜진 프로그램에서 고르기", self._pick))

    def _pick(self) -> None:
        names = self.programs()
        if not names:
            self._say("켜진 프로그램을 찾지 못했어요. 실행 파일 이름을 직접 적어 주세요.")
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
            self._say(str(exc))
            return
        self._clear_form(self.name_entry, self.program_entry)
        self._say(HELP, GREY)

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        width = self._clear_canvas()
        records = self.store.records(date.today())
        week = sum(record.week for record in records)
        self._set_top(f"최근 7일 {duration_text(week)}" if week else "")
        if not records:
            self._draw_empty(width, "아직 기록이 없어요", "게임을 하면 얼마나 했는지 여기에 적어 둘게요.")
            return
        y: float = self._top_height
        for record in records:
            y = self._game_panel(record, y, width)
        self._finish(width, y)

    def _game_panel(self, record: GameRecord, y: float, width: int) -> float:
        tag, end = self._panel(y, PANEL_H, width)
        self._text(tag, 28, y + 30, fit(record.name, (FONT, 12, "bold"), width - 100), 12, bold=True)
        times = [f"{label} {duration_text(minutes)}" for label, minutes in
                 (("오늘", record.today), ("최근 7일", record.week), ("모두", record.total)) if minutes]
        detail = ", ".join(times or ["아직 안 했어요"])
        if record.program:
            detail += f" ({record.program})"
        self._text(tag, 28, y + 52, fit(detail, (FONT, 9), width - 100), 9, color=GREY)
        self._delete_button(record.id, width - 34, y + PANEL_H / 2, tag)
        return end
