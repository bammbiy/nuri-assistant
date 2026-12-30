from __future__ import annotations

import tkinter as tk
from datetime import datetime
from collections.abc import Callable

from ...companion import EXPRESSIONS, ConversationStore, Persona
from ...manga import shapes
from ...manga.kit import balloon_kind
from ...manga.shapes import balloon_size
from ..studio import studio_of
from ..theme import FONT, GREY, HEAD, INK, LINE, PAPER, entry, fit_height
from .cards import SIDE, ScrollCanvasMixin

WIDTH = 480
PAD = 16
LIMIT = 500
TEXT_FONT = (FONT, 10)
META_FONT = (FONT, 8)
WEEKDAYS = "월화수목금토일"
HEADER = 104
FACE = 60  # panel with her face beside the first line of a turn
FACE_GAP = 24


def clean_content(role: str, content: str) -> str:
    """Stored assistant turns start with an [expression] tag; the log shows the words only."""

    if role == "assistant" and content.startswith("["):
        return content.split("]", 1)[-1].strip()
    return content


def mood_of(role: str, content: str) -> str:
    tag = content[1:].split("]", 1)[0].strip().lower() if role == "assistant" and content.startswith("[") else ""
    return tag if tag in EXPRESSIONS else "neutral"


def day_label(moment: datetime, today: datetime) -> str:
    if moment.date() == today.date():
        return "오늘"
    if (today.date() - moment.date()).days == 1:
        return "어제"
    year = f"{moment.year}년 " if moment.year != today.year else ""
    return f"{year}{moment.month}월 {moment.day}일 ({WEEKDAYS[moment.weekday()]})"


def time_label(moment: datetime) -> str:
    half = "오전" if moment.hour < 12 else "오후"
    hour = moment.hour % 12 or 12
    return f"{half} {hour}:{moment.minute:02d}"


class ConversationLogWindow(ScrollCanvasMixin, tk.Toplevel):
    """Transcript as a manga page: her eyes in the top panel, balloons shaped by the mood of each reply, boxes for me."""

    def __init__(self, master: tk.Misc, store: ConversationStore, persona: Persona) -> None:
        super().__init__(master)
        self.studio = studio_of(master)
        self.kit = self.studio.kit
        self.page, self.faint = (INK, LINE) if self.kit.dark else (PAPER, GREY)
        self.title(f"{persona.name} 대화 기록")
        self.configure(bg=self.page)
        self.geometry(f"{WIDTH}x{fit_height(self, 660)}")
        self.minsize(400, 400)
        self.persona = persona
        self.rows = [dict(row, content=clean_content(row["role"], row["content"]), mood=mood_of(row["role"], row["content"]))
                     for row in store.recent(persona.id, limit=LIMIT)]
        self._query = ""
        self._waiting: list[tuple[float, float, Callable[[], None]]] = []  # balloons not scrolled to yet

        self.header = tk.Canvas(self, height=HEADER, width=1, bg=self.page, highlightthickness=0, bd=0)
        self.header.pack(fill="x")
        self.header.bind("<Configure>", lambda event: self._draw_header(event.width))

        self.search = entry(self, width=30)
        self.search.pack(side="bottom", fill="x", padx=SIDE, pady=(6, SIDE), ipady=6)
        self._hint = True
        self.search.insert(0, "대화에서 찾기")
        self.search.configure(fg=GREY)
        self.search.bind("<FocusIn>", self._clear_hint)
        self.search.bind("<KeyRelease>", lambda _event: self._search())

        self._at_end = True
        self._add_canvas(bg=self.page)
        self.canvas.bind("<Configure>", lambda _event: self.refresh(scroll_end=self._at_end))
        self.bind("<Escape>", lambda _event: self.destroy())

    def destroy(self) -> None:
        self.studio.forget()
        super().destroy()

    def _draw_header(self, width: int) -> None:
        canvas, kit, spot = self.header, self.kit, self.studio.spot
        canvas.delete("all")
        points = shapes.panel(kit, SIDE - kit.gap / 2, HEADER - 8, 0, SIDE, width - SIDE, flat_top=True)
        name_w = 40 + 24 * len(self.persona.name)
        self.studio.panel(canvas, points, fill=spot, weight=3, decor=(
            ("pattern", SIDE, -20, width, HEADER, PAPER), ("face", "neutral", width - 150, 54, 1.3),
            ("fill", [(18, 18), (18 + name_w, 18), (12 + name_w, 58), (18, 58)], INK, True)))
        canvas.create_text(28, 38, text=self.persona.name, anchor="w", font=(HEAD, 22), fill=PAPER)
        more = f" (최근 {LIMIT}개)" if len(self.rows) >= LIMIT else ""
        label = canvas.create_text(24, 76, text=f"메시지 {len(self.rows)}개{more}", anchor="w", font=(FONT, 9, "bold"), fill=INK)
        x1, y1, x2, y2 = canvas.bbox(label)
        canvas.create_rectangle(x1 - 5, y1 - 2, x2 + 5, y2 + 2, fill=PAPER, outline="")
        canvas.tag_raise(label)

    # ----- search ---------------------------------------------------------------------

    def _clear_hint(self, _event=None) -> None:
        if self._hint:
            self.search.delete(0, "end")
            self.search.configure(fg=INK)
            self._hint = False

    def _search(self) -> None:
        self._query = "" if self._hint else self.search.get().strip()
        self.refresh(scroll_end=not self._query)

    # ----- drawing ----------------------------------------------------------------------

    def refresh(self, scroll_end: bool = False) -> None:
        canvas = self.canvas
        canvas.delete("all")
        self._waiting = []
        width = max(canvas.winfo_width(), 300)
        rows = [row for row in self.rows if self._query.lower() in row["content"].lower()] if self._query else self.rows
        if not rows:
            self._empty(width)
            return
        today = datetime.now()
        y, last_day, last_role = 8.0, None, None
        for row in rows:
            moment = _parse(row["created_at"])
            if moment and moment.date() != last_day:
                y = self._divider(day_label(moment, today), y, width)
                last_day, last_role = moment.date(), None
            y = (self._my_box if row["role"] == "user" else self._balloon)(row, moment, y, width, row["role"] != last_role)
            last_role = row["role"]
        canvas.configure(scrollregion=(0, 0, width, y + PAD))
        if scroll_end:
            canvas.yview_moveto(1.0)
        self._draw_visible()

    def _draw_visible(self) -> None:
        """Balloons are pictures; a long log draws only those near the visible part."""

        top = self.canvas.canvasy(0) - 200
        bottom = top + max(self.canvas.winfo_height(), 300) + 400
        waiting, self._waiting = self._waiting, []
        for y1, y2, draw in waiting:
            if y2 >= top and y1 <= bottom:
                draw()
            else:
                self._waiting.append((y1, y2, draw))

    def _empty(self, width: int) -> None:
        canvas = self.canvas
        height = max(canvas.winfo_height(), 240)
        points = shapes.panel(self.kit, 0, height, 1, SIDE, width - SIDE, flat_top=True, flat_bottom=True)
        self.studio.panel(canvas, points, weight=3, decor=(("face", "thinking", width / 2, height - 100, 0.95),))
        title = "찾는 대화가 없어요" if self._query else "아직 대화가 없어요"
        canvas.create_text(width / 2, 40, text=title, font=(HEAD, 15), fill=INK)
        hint = "다른 낱말로 찾아보세요." if self._query else f"캐릭터에 마우스를 올리고 {self.persona.name}에게 말을 걸어 보세요."
        canvas.create_text(width / 2, 66, text=hint, font=TEXT_FONT, fill=GREY, width=width - 60, justify="center")
        canvas.configure(scrollregion=(0, 0, width, height))

    def _divider(self, label: str, y: float, width: int) -> float:
        self.canvas.create_text(width // 2, y + 14, text=label, font=(FONT, 9, "bold"), fill=self.faint)
        return y + 34

    def _stamp(self, moment: datetime | None, x: float, y: float, anchor: str) -> None:
        if moment:
            self.canvas.create_text(x, y, text=time_label(moment), anchor=anchor, font=META_FONT, fill=self.faint)

    def _my_box(self, row: dict, moment: datetime | None, y: float, width: int, _first: bool) -> float:
        canvas = self.canvas
        text = canvas.create_text(0, 0, text=row["content"], anchor="nw", width=int(width * 0.6), font=TEXT_FONT, fill=INK)
        x1, y1, x2, y2 = canvas.bbox(text)
        w, h = x2 - x1 + 26, y2 - y1 + 18
        left = width - PAD - 5 - w
        canvas.create_rectangle(left + 5, y + 5, left + w + 5, y + h + 5, fill=self.studio.spot, outline="")
        canvas.create_rectangle(left, y, left + w, y + h, fill=PAPER, outline=INK, width=2)
        canvas.coords(text, left + 13, y + 9)
        canvas.tag_raise(text)
        self._stamp(moment, left - 7, y + h, "se")
        return y + h + 18

    def _balloon(self, row: dict, moment: datetime | None, y: float, width: int, first: bool) -> float:
        canvas, kind = self.canvas, balloon_kind(row["mood"])
        left = PAD + FACE + FACE_GAP
        text = canvas.create_text(0, 0, text=row["content"], width=width - left - PAD - 104, anchor="nw", font=TEXT_FONT, fill=INK)
        x1, y1, x2, y2 = canvas.bbox(text)
        w, h, power = balloon_size(x2 - x1, y2 - y1, kind)
        w = max(w, 80)
        canvas.coords(text, left + w / 2 - (x2 - x1) / 2, y + h / 2 - (y2 - y1) / 2)
        self._stamp(moment, left + w + 6, y + h, "sw")

        def draw() -> None:
            if first:
                panel = [(PAD, y + 4), (PAD + FACE, y), (PAD + FACE - 4, y + FACE), (PAD, y + FACE)]
                self.studio.panel(canvas, panel, fill=self.studio.spot, decor=(("face", row["mood"], PAD + 29, y + 31, 0.37),))
            tip = (PAD + FACE + 4, y + min(h * 0.8, 44)) if first else None
            self.studio.balloon(canvas, (left, y, w, h), kind, power, tip=tip, halo=self.kit.dark)
            canvas.tag_raise(text)

        self._waiting.append((y, y + max(h, FACE), draw))
        return y + max(h, FACE if first else 0) + 12

    def _scroll(self, event: tk.Event) -> None:
        super()._scroll(event)
        self._draw_visible()
        self._at_end = self.canvas.yview()[1] >= 0.999


def _parse(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
