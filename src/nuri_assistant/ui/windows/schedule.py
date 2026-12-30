from __future__ import annotations

import tkinter as tk
from datetime import date, datetime, time, timedelta

from ...announcements import day_line
from ...companion import get_persona
from ...manga.kit import balloon_kind
from ...manga.shapes import balloon_size
from ...schedule import Event, ScheduleStore, WhenError, default_remind_at, parse_when
from ..theme import FONT, GREY, HEAD, INK, PAPER, fit
from .cards import SIDE, CardListWindow, clock_text

WIDTH = 480
DAYS = 60
ROW = 46
FOOT = 126  # the assistant's panel at the end of the page
WEEKDAYS = "월화수목금토일"


class ScheduleWindow(CardListWindow):
    """Agenda of the next 60 days: a week strip, a panel per day, and a word from the assistant."""

    TOP = 172
    FACE = False

    def __init__(self, master: tk.Misc, store: ScheduleStore) -> None:
        super().__init__(master, store, "일정", (WIDTH, 640), min_height=420)
        self._week: tuple[int, ...] = ()
        self.title_entry, self.when_entry = self._add_page(("일정 제목", 9), ("언제 (예: 내일 오후 3시)", 11))

    def _add(self) -> None:
        title, when_text = self._value(self.title_entry), self._value(self.when_entry)
        if not title:
            self._say("일정 제목을 적어 주세요.")
            return
        if not when_text:
            self._say("언제인지 적어 주세요. 예: 내일 오후 3시")
            return
        now = datetime.now()
        try:
            when = parse_when(when_text, now)
        except WhenError as exc:
            self._say(str(exc))
            return
        self.store.add(title, when.start, when.all_day, default_remind_at(when.start, when.all_day, now))
        self._clear_form(self.title_entry, self.when_entry)
        self._say("")

    # ----- drawing ------------------------------------------------------------------

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        width = self._clear_canvas()
        now = datetime.now()
        today = now.date()
        start = datetime.combine(today, time(0, 0))
        events = self.store.between(start, start + timedelta(days=DAYS + 1))
        by_day: dict[date, list[Event]] = {}
        for event in events:
            by_day.setdefault(event.start.date(), []).append(event)
        upcoming = sum(1 for event in events if event.all_day or event.start >= now)
        week = tuple(len(by_day.get(today + timedelta(days=i), ())) for i in range(7))
        if (today, *week) != self._week:
            self._week, self._top_drawn = (today, *week), None
        self._set_top(f"앞으로 {DAYS}일, {upcoming}개 남음" if events else f"앞으로 {DAYS}일")
        if not events:
            self._draw_empty(width, "등록된 일정이 없어요", "비서에게 \"내일 3시에 회의 잡아줘\"라고\n말해 보세요.")
            return
        y: float = self._top_height
        for day, day_events in by_day.items():
            y = self._day_panel(day, day_events, now, y, width)
        self._foot(len(by_day.get(today, ())), max(y, self.canvas.winfo_height() - FOOT - 4), y, width)

    def _paint_top(self, width: int, bottom: int) -> None:
        super()._paint_top(width, bottom)
        canvas, spot, step = self.canvas, self.studio.spot, (width - 2 * SIDE - 16) / 7
        today = self._week[0]
        top = bottom - self.TOP + 112
        for i, count in enumerate(self._week[1:]):
            day, x = today + timedelta(days=i), SIDE + 8 + step * (i + 0.5)
            if i == 0:
                canvas.create_rectangle(x - 25, top - 2, x + 25, top + 44, fill=spot if self.kit.dark else INK, outline="", tags="top")
            dark = i == 0 and not self.kit.dark
            canvas.create_text(x, top + 8, text=WEEKDAYS[day.weekday()], font=(FONT, 9, "bold"), fill=spot if dark else GREY if i else INK, tags="top")
            canvas.create_text(x, top + 25, text=day.day, font=(HEAD, 13), fill=PAPER if dark else INK, tags="top")
            shown = min(count, 4)
            for n in range(shown):
                left = x - shown * 5 + n * 10 + 1
                canvas.create_rectangle(left, top + 37, left + 8, top + 40, fill=spot if dark else INK, outline="", tags="top")

    def _day_panel(self, day: date, events: list[Event], now: datetime, y: float, width: int) -> float:
        kit, spot = self.kit, self.studio.spot
        delta = (day - now.date()).days
        height, lean = max(28 + len(events) * ROW, 82), kit.slant * 4
        if delta == 0:
            height = max(height, 104)
            column, number, name = (spot, INK, INK) if kit.dark else (INK, PAPER, spot)
        else:
            column, number, name = PAPER, INK, GREY
        side = [(SIDE, y - 20), (84 + lean, y - 20), (84 - lean, y + height + 20), (SIDE, y + height + 20)]
        rule = [(84 + lean, y - 20), (86 + lean, y - 20), (86 - lean, y + height + 20), (84 - lean, y + height + 20)]
        tag, end = self._panel(y, height, width, weight=3 if delta == 0 else 2, decor=(("fill", side, column, True), ("fill", rule, INK, True)))
        middle = y + (height / 2 if delta == 0 else 41)
        self._text(tag, 47, middle - 8, str(day.day), 24, head=True, color=number, anchor="center")
        label = {0: "오늘", 1: "내일", 2: "모레"}.get(delta) or (f"{day.month}월 {WEEKDAYS[day.weekday()]}")
        self._text(tag, 47, middle + 17, label, 9, bold=True, color=name, anchor="center")
        soon = next((event for event in events if not event.all_day and event.start >= now), None) if delta == 0 else None
        for i, event in enumerate(events):
            self._event_row(tag, event, now, y + (height - len(events) * ROW) / 2 + ROW * (i + 0.5), width, event is soon)
        return end

    def _event_row(self, tag: str, event: Event, now: datetime, cy: float, width: int, soon: bool) -> None:
        past = not event.all_day and event.start < now
        color = GREY if past else INK
        half = "종일" if event.all_day else clock_text(event.start)
        self._text(tag, 100, cy - 11, f"{half}, {_remind_text(event, past)}", 9, color=GREY)
        right = width - 48
        chip = _until(event.start - now) if soon else "캘린더" if event.imported else ""
        if chip:
            shape = [(right - 74, cy - 11), (right, cy - 11), (right - 4, cy + 11), (right - 78, cy + 11)]
            self.canvas.create_polygon(*[v for p in shape for v in p], fill=self.studio.spot if soon else PAPER, outline=INK,
                                       width=2 if soon else 1, tags=tag)
            self._text(tag, right - 39, cy, chip, 9, bold=True, anchor="center")
            right -= 86
        self._text(tag, 100, cy + 9, fit(event.title, (FONT, 12, "bold"), int(right - 100)), 12, bold=True, color=color)
        if not event.imported:  # imported ones are read-only: removed in the calendar app
            self._delete_button(event.id, width - 32, cy, tag)

    def _foot(self, count: int, y: float, last: float, width: int) -> None:
        """Her panel sits at the bottom of the window, or after the last day on a long page."""

        spot, kit = self.studio.spot, self.kit
        if y - last > 56:
            tag, _ = self._panel(last, y - last, width)
            self._text(tag, 24, last + 28, f"그 뒤로 {DAYS}일 안에는 비어 있어요", 10, color=GREY)
        elif y > last:
            y = last
        height = FOOT + max(self.canvas.winfo_height() - 4 - y - FOOT, 0)
        self._panel(y, height, width, last=True, weight=3, decor=(
            ("pattern", SIDE, y, width - 2 * SIDE, height, INK if kit.dark else spot), ("face", "happy", 106, y + height - 56, 0.7)))
        tag = self._panel_tag(self._panels)
        text = self._text(tag, 0, 0, day_line(get_persona(self.studio.persona_id), count), 10, bold=True, anchor="center", justify="center",
                          width=width - 290)
        x1, y1, x2, y2 = self.canvas.bbox(text)
        kind = balloon_kind("angry" if kit.bolt else "neutral")
        w, h, power = balloon_size(x2 - x1, y2 - y1, kind)
        cx, cy = 190 + (width - 190 - SIDE) / 2, y + height / 2 + 2
        self.canvas.coords(text, cx, cy)
        self.studio.balloon(self.canvas, (cx - w / 2, cy - h / 2, w, h), kind, power, tip=(176, cy + 16), halo=True, tags=tag)
        self.canvas.tag_raise(text)
        self._finish(width, y + height - SIDE)


def _until(left: timedelta) -> str:
    minutes = int(left.total_seconds() // 60)
    return f"{minutes // 60}시간 뒤" if minutes >= 60 else f"{max(minutes, 1)}분 뒤"


def _remind_text(event: Event, past: bool) -> str:
    if past:
        return "지난 일정"
    if event.remind_at is None:
        return "알림 없음"
    if event.reminded:
        return "알림 완료"
    return f"알림 {event.remind_at.strftime('%H:%M')}" if event.remind_at.date() == event.start.date() \
        else f"알림 {event.remind_at.strftime('%m/%d %H:%M')}"
