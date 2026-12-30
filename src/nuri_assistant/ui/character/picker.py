from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence

from ...companion import Persona
from ...manga import get_kit
from ...manga.kit import TONE
from ...manga.shapes import balloon_size, focus_lines, pattern
from .. import ink
from ..ink import Sheet
from ..studio import EYES, studio_of
from ..theme import FONT, GREY, HEAD, INK, PAPER, button, set_spot

WIDTH, HEIGHT = 880, 640
MARGIN = 12
ROWS = ((78, 330), (338, 590))  # y of the two rows
COLUMNS = 4
WIDE, NARROW = 322, 176  # panels of the row with the chosen assistant
LEAN = 8
FRAME_MS = 83
STEPS = (0.3, 0.75, 1.04, 1.0)  # how far a new choice has grown, twelve drawings a second
SCALE = 0.98

Box = tuple[float, float]


class CharacterPicker(tk.Toplevel):
    """Start-up screen for choosing which secretary to work with.

    Everyone is an inked page; the chosen one gets a wide panel in colour and says a word.
    """

    def __init__(self, master: tk.Misc, personas: Sequence[Persona], current_id: str,
                 on_pick: Callable[[str, bool], None], remember: bool = False) -> None:
        super().__init__(master)
        # Registered first: if building the panels fails, closing still starts the app.
        self.protocol("WM_DELETE_WINDOW", lambda: self._pick(self.current_id))
        self.bind("<Escape>", lambda _event: self._pick(self.current_id))
        self.bind("<Return>", lambda _event: self._pick(self.chosen))
        self.title("비서 선택")
        self.configure(bg=PAPER)
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.personas = list(personas)
        self.current_id = self.chosen = current_id
        self.on_pick = on_pick
        self.remember = tk.BooleanVar(value=remember)
        self.studio = studio_of(master)
        self._done = False
        self._turn = 0

        self.canvas = tk.Canvas(self, width=WIDTH, height=HEIGHT, bg=PAPER, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.canvas.create_text(WIDTH - 150, 614, text="컷을 누르면 비서가 바뀌어요", anchor="e", font=(FONT, 9), fill=GREY)
        self._draw_remember()
        for persona in self.personas:
            name = f"panel_{persona.id}"
            self.canvas.tag_bind(name, "<Button-1>", lambda _event, persona_id=persona.id: self.choose(persona_id))
            self.canvas.tag_bind(name, "<Double-Button-1>", lambda _event, persona_id=persona.id: self._pick(persona_id))
        for key, step in (("<Left>", -1), ("<Right>", 1), ("<Up>", -COLUMNS), ("<Down>", COLUMNS)):
            self.bind(key, lambda _event, step=step: self._move(step))
        self._start: tk.Widget | None = None
        self._draw(range(len(ROWS)), 1.0)
        self._settle()

        self._center()
        self.focus_force()

    # ----- choosing -----------------------------------------------------------------------

    def _index(self, persona_id: str) -> int:
        return next((i for i, persona in enumerate(self.personas) if persona.id == persona_id), 0)

    def _move(self, step: int) -> None:
        self.choose(self.personas[(self._index(self.chosen) + step) % len(self.personas)].id)

    def choose(self, persona_id: str) -> None:
        if persona_id == self.chosen:
            return
        rows = {self._index(self.chosen) // COLUMNS, self._index(persona_id) // COLUMNS}
        self._before, self.chosen = self.chosen, persona_id
        self._turn += 1
        self.canvas.delete("word")
        if self.studio.lively:
            self._grow(0, rows, self._turn)
        else:
            self._draw(rows, 1.0)
            self._settle()

    def _grow(self, step: int, rows: set[int], turn: int) -> None:
        if turn != self._turn or not self.winfo_exists():
            return
        self._draw(rows, STEPS[step])
        if step + 1 < len(STEPS):
            self.after(FRAME_MS, self._grow, step + 1, rows, turn)
        else:
            self._settle()

    def _settle(self) -> None:
        """What appears once the panels stand still: her head over the frame, her line, the start button."""

        canvas, kit = self.canvas, get_kit(self.chosen)
        canvas.delete("word")
        index = self._index(self.chosen)
        persona = self.personas[index]
        x1, x2 = self._spans(index // COLUMNS, 1.0)[index % COLUMNS]
        eyes = self._eyes(x1, x2, index // COLUMNS, 1.0)
        if index // COLUMNS == 0 and ink.available():
            picture = self.studio.face_picture("happy", SCALE, persona_id=persona.id)
            if picture is not None:
                sheet = Sheet(x1, 0, x2, ROWS[0][0] + 3)
                sheet.picture(picture, eyes[0] - EYES[0] * SCALE, eyes[1] - EYES[1] * SCALE)
                ink.show(canvas, sheet.photo(self), sheet.left, 0, ("word", f"panel_{persona.id}"))
        text = canvas.create_text(0, 0, text=kit.pick, font=(FONT, 11, "bold"), fill=INK, tags="word")
        bx1, by1, bx2, by2 = canvas.bbox(text)
        w, h, power = balloon_size(bx2 - bx1, by2 - by1, "normal")
        cx = eyes[0] + 70 + w / 2
        if cx + w / 2 > WIDTH - MARGIN:
            cx = eyes[0] - 90 - w / 2
        cy = 40
        canvas.coords(text, cx, cy)
        tip = (eyes[0] + (34 if cx > eyes[0] else -50), 56) if index // COLUMNS == 0 else None
        self.studio.balloon(canvas, (cx - w / 2, cy - h / 2, w, h), "normal", power, tip=tip, bend=3, tags="word")
        canvas.tag_raise(text)
        if self._start is not None:
            self._start.destroy()
        before = self.studio.spot
        set_spot(kit.spot)
        self._start = button(canvas, f"{persona.name}{_with(persona.name)} 시작", lambda: self._pick(self.chosen))
        set_spot(before)
        canvas.create_window(WIDTH - MARGIN, 614, window=self._start, anchor="e", tags="word")

    # ----- drawing ------------------------------------------------------------------------

    def _share(self, index: int, grown: float) -> float:
        """How far a panel is open: 1 chosen, 0 not."""

        persona_id = self.personas[index].id
        if persona_id == self.chosen:
            return grown
        return 1 - grown if persona_id == getattr(self, "_before", None) else 0.0

    def _spans(self, row: int, grown: float) -> list[Box]:
        """Left and right of the panels in a row."""

        first = row * COLUMNS
        count = min(COLUMNS, len(self.personas) - first)
        shares = [self._share(first + i, grown) for i in range(count)]
        inner = WIDTH - 2 * MARGIN
        even = inner / COLUMNS
        open_row = min(max(sum(shares), 0), 1)
        widths = [even + ((WIDE if share else 0) * share + NARROW * (1 - share) * open_row + even * (1 - open_row) - even
                          if open_row else 0) for share in shares]
        scale = inner / sum(widths) if count == COLUMNS else 1
        spans, x = [], float(MARGIN)
        for width in widths:
            spans.append((x, x + width * scale - 6))
            x += width * scale
        if count == COLUMNS:
            spans[-1] = (spans[-1][0], WIDTH - MARGIN)
        return spans

    @staticmethod
    def _eyes(x1: float, x2: float, row: int, share: float) -> Box:
        return (x1 + x2) / 2 + 26 * share, ROWS[row][1] - 114 * SCALE

    def _draw(self, rows, grown: float) -> None:
        for row in rows:
            spans = self._spans(row, grown)
            for column, (x1, x2) in enumerate(spans):
                self._panel(row * COLUMNS + column, row, column, len(spans), x1, x2, grown)

    def _panel(self, index: int, row: int, column: int, count: int, x1: float, x2: float, grown: float) -> None:
        persona, canvas = self.personas[index], self.canvas
        kit, share = get_kit(persona.id), max(self._share(index, grown), 0.0)
        (y1, y2), lean = ROWS[row], LEAN * (-1 if row else 1)
        a, b = lean if column else 0, lean if column < count - 1 else 0
        shape = [(x1 + a, y1), (x2 + b, y1), (x2 - b, y2), (x1 - a, y2)]
        name = f"panel_{persona.id}"
        canvas.delete(name)
        eyes = self._eyes(x1, x2, row, min(share, 1))
        chosen = share > 0.5
        if ink.available():
            sheet = Sheet(x1 - 12, y1 - 4, x2 + 12, y2 + 4)
            inner = Sheet(x1 - 12, y1 - 4, x2 + 12, y2 + 4)
            mood = "happy" if chosen else "neutral"
            sheet.fill(shape, kit.spot if chosen else PAPER)
            for polygon in focus_lines(*eyes, 130, 120, 70) if chosen else pattern("dot", x1 - 20, y1, x2 - x1 + 50, y2 - y1):
                inner.fill(polygon, PAPER if chosen else TONE)
            picture = self.studio.face_picture(mood, SCALE, mono=not chosen, persona_id=persona.id)
            if picture is not None:
                inner.picture(picture, eyes[0] - EYES[0] * SCALE, eyes[1] - EYES[1] * SCALE)
            sheet.clipped(shape, inner)
            sheet.line(shape, INK, 4 if chosen else 2)
            ink.show(canvas, sheet.photo(self), sheet.left, sheet.top, name)
        else:
            canvas.create_polygon(*ink.flat(shape), fill=kit.spot if chosen else PAPER, outline=INK, width=4 if chosen else 2, tags=name)

        # Name plate over the lower left corner
        size, small = 20 if chosen else 15, persona.archetype.split("(")[0]
        px, py = shape[3][0] + 8, y2 - 8
        title = canvas.create_text(px + 10, py - 34 - (6 if chosen else 0), text=persona.name, anchor="w", font=(HEAD, size), fill=PAPER, tags=name)
        about = canvas.create_text(px + 10, py - 13, text=small, anchor="w", font=(FONT, 9, "bold"), fill=kit.spot, tags=name)
        right = max(canvas.bbox(title)[2], canvas.bbox(about)[2]) + 12
        top = canvas.bbox(title)[1] - 5
        plate = canvas.create_polygon(px, top, right, top, right - 5, py, px, py, fill=INK, outline="", tags=name)
        canvas.tag_lower(plate, title)

    def _draw_remember(self) -> None:
        canvas, y = self.canvas, 614
        box = canvas.create_rectangle(20, y - 8, 36, y + 8, fill=PAPER, outline=INK, width=2, tags="remember")
        tick = canvas.create_line(23, y, 27, y + 5, 37, y - 9, fill=INK, width=3, tags="remember")
        canvas.create_text(46, y, text="다음부터 이 화면 없이 바로 시작 (메뉴의 비서 선택에서 바꿀 수 있어요)", anchor="w", font=(FONT, 10), fill=INK,
                           tags="remember")

        def paint() -> None:
            canvas.itemconfigure(tick, state="normal" if self.remember.get() else "hidden")

        def toggle(_event: tk.Event) -> None:
            self.remember.set(not self.remember.get())
            paint()

        canvas.tag_bind("remember", "<Button-1>", toggle)
        canvas.tag_bind("remember", "<Enter>", lambda _event: canvas.itemconfigure(box, fill=self.studio.spot))
        canvas.tag_bind("remember", "<Leave>", lambda _event: canvas.itemconfigure(box, fill=PAPER))
        paint()

    # ----- window -------------------------------------------------------------------------

    def _center(self) -> None:
        self.update_idletasks()
        x = max((self.winfo_screenwidth() - WIDTH) // 2, 0)
        y = max((self.winfo_screenheight() - HEIGHT) // 2 - 20, 0)
        self.geometry(f"+{x}+{y}")

    def _pick(self, persona_id: str) -> None:
        if self._done:
            return
        self._done = True
        remember = self.remember.get()
        self.destroy()
        self.studio.forget()
        self.on_pick(persona_id, remember)


def _with(name: str) -> str:
    """와/과 after the name."""

    return "과" if "가" <= name[-1:] <= "힣" and (ord(name[-1]) - 0xAC00) % 28 else "와"
