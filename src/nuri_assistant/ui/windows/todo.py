from __future__ import annotations

import tkinter as tk
from datetime import date, datetime

from ...manga import shapes
from ...schedule import WhenError, parse_when
from ...todo import Todo, TodoStore
from ..theme import FONT, GREY, HEAD, INK, PAPER, fit
from .cards import FRAME_MS, SIDE, CardListWindow, clock_text

WIDTH = 480
ROW = 32
TALL_ROW = 46  # with the due date below the title
CHEER_MS = 6 * FRAME_MS  # the ticked row stays this long before it moves to the finished ones


class TodoWindow(CardListWindow):
    """Open to-dos in panels: overdue inked black, today, later, finished. Tick the box to finish one."""

    def __init__(self, master: tk.Misc, store: TodoStore) -> None:
        super().__init__(master, store, "할 일", (WIDTH, 600), min_height=380)
        self._cheer = False
        self.title_entry, self.due_entry = self._add_page(("할 일", 11), ("기한 (예: 금요일)", 10))

    def _add(self) -> None:
        title, due_text = self._value(self.title_entry), self._value(self.due_entry)
        if not title:
            return
        due, all_day = None, True
        if due_text:
            try:
                when = parse_when(due_text.replace("까지", " "), datetime.now())
            except WhenError as exc:
                self._say(str(exc))
                return
            due, all_day = when.start, when.all_day
        self.store.add(title, due, all_day)
        self._clear_form(self.title_entry, self.due_entry)
        self._say("")

    # ----- drawing ----------------------------------------------------------------------

    def refresh(self) -> None:
        if not self.winfo_exists():
            return
        width = self._clear_canvas()
        todos, done = self.store.open(), self.store.recently_done(5)
        today = datetime.now().date()
        late = [todo for todo in todos if todo.due and todo.due.date() < today]
        now = [todo for todo in todos if todo.due and todo.due.date() == today]
        later = [todo for todo in todos if todo not in late and todo not in now]
        self._set_top(f"{len(todos)}개 남음" if todos else "", "happy" if self._cheer or not todos else self.kit.worry if late else "neutral")
        if not todos and not done:
            self._draw_empty(width, "할 일이 없어요", "위에 적거나 비서에게\n\"보고서 금요일까지 해야 해\"라고 말해 보세요.")
            return
        y: float = self._top_height
        if late:
            y = self._late_panel(late, y, width, today)
        if now:
            tag, end = self._panel(y, 62 + len(now) * ROW, width, weight=3)
            self._text(tag, 24, y + 32, "오늘", 16, head=True)
            for i, todo in enumerate(now):
                due = "" if todo.all_day else clock_text(todo.due)
                self._row(tag, todo, 24, y + 62 + i * ROW, width - 24, due)
            y = end
        self._cheer, cheer = False, self._cheer
        self._last_panels(later, done, y, width, cheer)

    def _late_panel(self, late: list[Todo], y: float, width: int, today: date) -> float:
        kit, spot = self.kit, self.studio.spot
        # On a black page an inked panel would vanish, so that one takes the colour.
        fill, text, accent = (spot, INK, INK) if kit.dark else (INK, PAPER, spot)
        height = 54 + len(late) * TALL_ROW
        lines = PAPER if kit.dark or kit.motif in ("dot", "slash") else spot
        tag, end = self._panel(y, height, width, fill=fill, weight=3, decor=(("burst", width / 2, y + height / 2, width - 20, height, lines),))
        for i, todo in enumerate(late):
            cy = y + 27 + TALL_ROW / 2 + i * TALL_ROW
            self._check(tag, todo, 26, cy)
            room = width - 54 - (170 if i == 0 else 60)
            self._text(tag, 54, cy - 13, f"{(today - todo.due.date()).days}일 지남", 10, bold=True, color=accent)
            self._text(tag, 54, cy + 9, fit(todo.title, (HEAD, 14), room), 14, head=True, color=text)
            self._delete_button(todo.id, width - 32, cy, tag, on_ink=not kit.dark, back=fill)
        self.studio.word(self.canvas, width - 98, y + 27 + TALL_ROW / 2, kit.late, 40 if len(kit.late) < 3 else 32,
                         PAPER if kit.dark else spot, INK, 8, tags=tag)
        return end

    def _last_panels(self, later: list[Todo], done: list[Todo], y: float, width: int, cheer: bool) -> None:
        kit, canvas = self.kit, self.canvas
        need = max(66 + len(later) * TALL_ROW if later else 0, 96 + len(done) * 28 if done else 0)
        if not need:
            self._finish(width, y)
            return
        height = max(need, canvas.winfo_height() - y - 4)
        index = self._panels + 1
        whole = shapes.edge(kit, y + kit.gap / 2, index, SIDE, width - SIDE, bolt=False)
        whole += [(width - SIDE, y + height - kit.gap / 2), (SIDE, y + height - kit.gap / 2)]
        left = right = whole
        x = 24.0
        if later and done:
            left, right = shapes.split(whole, width * 0.56, kit.slant * 6, max(kit.gap, 8))
            x = width * 0.56 + 18
        if later:
            tag, _ = self._panel(y, height, width, points=left)
            self._text(tag, 24, y + 36, "다음", 16, head=True)
            right_side = (width * 0.56 if done else width) - 22
            for i, todo in enumerate(later):
                self._row(tag, todo, 24, y + 68 + i * TALL_ROW, right_side, todo.due_text if todo.due else "", below=True)
        if done:
            tag, _ = self._panel(y, height, width, points=right)
            self._text(tag, x, y + 36, "끝낸 일", 16, head=True)
            for i, todo in enumerate(done):
                cy = y + 66 + i * 28
                self._check(tag, todo, x, cy)
                font = (FONT, 10, "overstrike")
                canvas.create_text(x + 26, cy, text=fit(todo.title, font, int(width - 40 - x - 26)), anchor="w", font=font, fill=GREY, tags=tag)
                self._delete_button(todo.id, width - 28, cy, tag)
            wx, wy = width - 58, y + 80 + len(done) * 28
            if cheer:
                self._slam(wx, wy, kit.done, 26, width=5)
            else:
                self.studio.word(canvas, wx, wy, kit.done, 26, width=5, tags=tag)
        self._finish(width, y + height)

    def _row(self, tag: str, todo: Todo, x: float, cy: float, right: float, due: str, below: bool = False) -> None:
        self._check(tag, todo, x, cy)
        due_item = None
        if due:
            due_item = self._text(tag, x + 26, cy + 19, due, 9, color=GREY) if below else \
                self._text(tag, right - 26, cy, due, 9, color=GREY, anchor="e")
        end = right - 24 if below or due_item is None else self.canvas.bbox(due_item)[0] - 8
        title = self._text(tag, x + 26, cy, fit(todo.title, (FONT, 11, "bold"), int(end - x - 26)), 11, bold=True)
        self.canvas.addtag_withtag(f"title_{todo.id}", title)
        self._delete_button(todo.id, right - 8, cy, tag)

    def _check(self, tag: str, todo: Todo, x: float, cy: float) -> None:
        canvas, name = self.canvas, f"check_{todo.id}"
        box = canvas.create_rectangle(x, cy - 8, x + 16, cy + 8, fill=PAPER, outline=INK, width=2, tags=(tag, name))
        if todo.done:
            self._tick(todo.id, x, cy, tag)
        canvas.tag_bind(name, "<Enter>", lambda _event: canvas.itemconfigure(box, fill=self.studio.spot))
        canvas.tag_bind(name, "<Leave>", lambda _event: canvas.itemconfigure(box, fill=PAPER))
        canvas.tag_bind(name, "<Button-1>", lambda _event: self._toggle(todo, x, cy))

    def _tick(self, todo_id: int, x: float, cy: float, tag: str) -> None:
        self.canvas.create_line(x + 3, cy, x + 7, cy + 5, x + 17, cy - 9, fill=INK, width=3, tags=(tag, f"check_{todo_id}"))

    # ----- interaction --------------------------------------------------------------

    def _toggle(self, todo: Todo, x: float, cy: float) -> None:
        self.store.set_done(todo.id, not todo.done)
        if todo.done or not self.studio.lively:
            self.after_idle(self.refresh)
            return
        # Tick it, strike it through, let her be happy about it; then the row moves to the finished ones.
        self._cheer = True
        self._tick(todo.id, x, cy, "ticked")
        self._mood = "happy"
        self._draw_top(max(self.canvas.winfo_width(), self.min_width))
        self._strike(todo.id, 1)
        self.after(CHEER_MS, self.refresh)

    def _strike(self, todo_id: int, step: int) -> None:
        box = self.canvas.bbox(f"title_{todo_id}") if self.winfo_exists() else None
        if box is None:
            return
        x1, y1, x2, y2 = box
        self.canvas.create_line(x1, (y1 + y2) / 2, x1 + (x2 - x1) * step / 3, (y1 + y2) / 2, fill=INK, width=2, tags="ticked")
        if step < 3:
            self.after(FRAME_MS, self._strike, todo_id, step + 1)
