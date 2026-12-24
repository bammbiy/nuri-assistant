from __future__ import annotations

import tkinter as tk
from datetime import date, datetime, time, timedelta

from ...schedule import Event, ScheduleStore, WhenError, default_remind_at, format_day, parse_when
from ..theme import ACCENT, CARD, FONT, SUBTLE, TEXT, TODAY, fit
from .cards import PAD, CardListWindow, draw_card


WIDTH = 420
CARD_H = 58
DAYS = 60


class ScheduleWindow(CardListWindow):
    """Agenda of the next 60 days, grouped by day, drawn as pastel cards."""

    DELETE_PILL_HALF = 12
    DELETE_HOVER = "#fbe3ea"

    def __init__(self, master: tk.Misc, store: ScheduleStore) -> None:
        super().__init__(master, store, "일정", (WIDTH, 580), min_height=360)

        self.summary = self._add_summary(self._add_header("일정", bottom=10))
        self.title_entry, self.when_entry = self._add_form(("일정 제목", 16), ("언제 (예: 내일 오후 3시)", 20))
        self.notice = self._add_notice()
        self._add_card_list()

    def _add(self) -> None:
        title, when_text = self._value(self.title_entry), self._value(self.when_entry)
        if not title:
            self.notice.configure(text="일정 제목을 적어 주세요.")
            return
        if not when_text:
            self.notice.configure(text="언제인지 적어 주세요. 예: 내일 오후 3시")
            return
        now = datetime.now()
        try:
            when = parse_when(when_text, now)
        except WhenError as exc:
            self.notice.configure(text=str(exc))
            return
        self.store.add(title, when.start, when.all_day, default_remind_at(when.start, when.all_day, now))
        self.notice.configure(text="")
        self._clear_form(self.title_entry, self.when_entry)
        self.refresh()

    # ----- drawing ------------------------------------------------------------------

    def refresh(self) -> None:
        width = self._clear_canvas()
        today = datetime.now().date()
        start = datetime.combine(today, time(0, 0))
        events = self.store.between(start, start + timedelta(days=DAYS + 1))
        upcoming = sum(1 for event in events if event.all_day or event.start >= datetime.now())
        self.summary.configure(text=f"앞으로 {DAYS}일 · {upcoming}개 남음" if events else f"앞으로 {DAYS}일")
        if not events:
            self._draw_empty(width, "등록된 일정이 없어요", "비서에게 \"내일 3시에 회의 잡아줘\"라고\n말해 보세요.",
                             self._calendar_glyph, offset=30, top=120)
            return

        y = 4
        by_day: dict[date, list[Event]] = {}
        for event in events:
            by_day.setdefault(event.start.date(), []).append(event)
        for day, day_events in by_day.items():
            y = self._day_header(day, today, y, width)
            for event in day_events:
                y = self._card(event, y, width)
            y += 10
        self.canvas.configure(scrollregion=(0, 0, width, y + PAD))

    def _calendar_glyph(self, cx: int, cy: int) -> None:
        self.canvas.create_rectangle(cx - 16, cy - 50, cx + 16, cy - 20, fill=CARD, outline=ACCENT, width=2)
        self.canvas.create_rectangle(cx - 16, cy - 50, cx + 16, cy - 42, fill=ACCENT, outline=ACCENT)

    def _day_header(self, day: date, today: date, y: int, width: int) -> int:
        delta = (day - today).days
        relative = {0: "오늘", 1: "내일", 2: "모레"}.get(delta)
        color = TODAY if delta == 0 else ACCENT if delta < 3 else SUBTLE
        x = PAD
        if relative:
            label = self.canvas.create_text(x, y + 12, text=relative, anchor="w", font=(FONT, 11, "bold"), fill=color)
            x = self.canvas.bbox(label)[2] + 8
        self.canvas.create_text(x, y + 12, text=format_day(day), anchor="w", font=(FONT, 10), fill=SUBTLE if relative else TEXT)
        return y + 30

    def _card(self, event: Event, y: int, width: int) -> int:
        canvas = self.canvas
        x1, x2, y2 = PAD, width - PAD, y + CARD_H
        past = not event.all_day and event.start < datetime.now()
        draw_card(canvas, x1, y, x2, y2)
        # Accent stripe on the left edge
        canvas.create_rectangle(x1 + 1, y + 10, x1 + 4, y2 - 10, fill=SUBTLE if past else ACCENT, outline="")

        time_text = "종일" if event.all_day else event.start.strftime("%H:%M")
        canvas.create_text(x1 + 18, y + CARD_H // 2, text=time_text, anchor="w",
                           font=(FONT, 12, "bold"), fill=SUBTLE if past else TEXT)
        title_color = SUBTLE if past else TEXT
        title_font = (FONT, 11, "bold")
        canvas.create_text(x1 + 84, y + 20, text=fit(event.title, title_font, x2 - x1 - 130), anchor="w",
                           font=title_font, fill=title_color)
        canvas.create_text(x1 + 84, y + 40, text=_remind_text(event, past), anchor="w", font=(FONT, 9), fill=SUBTLE)

        if event.imported:  # read-only: removed in the calendar app, so no delete button
            canvas.create_text(x2 - 14, y + CARD_H // 2, text="캘린더", anchor="e", font=(FONT, 8), fill=SUBTLE)
        else:
            self._delete_button(event.id, x2 - 22, y + CARD_H // 2)
        return y2 + 8


def _remind_text(event: Event, past: bool) -> str:
    if past:
        return "지난 일정"
    if event.remind_at is None:
        return "알림 없음"
    if event.reminded:
        return "알림 완료"
    return f"알림 {event.remind_at.strftime('%H:%M')}" if event.remind_at.date() == event.start.date() \
        else f"알림 {event.remind_at.strftime('%m/%d %H:%M')}"
