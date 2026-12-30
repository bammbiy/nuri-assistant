from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from ...companion import ConfirmableAction
from ..ink import Sheet, available, box_points, flat, show
from ..studio import Studio
from ..theme import FONT, GREY, HEAD, INK, PAPER, fit


TAG = "confirm"
HEIGHT = 96
YES_LABELS = {"add": "등록", "done": "완료", "rename": "정리", "undo": "되돌리기"}
BUTTON_W, BUTTON_H = 72, 28


class ConfirmCard:
    """On-canvas card asking the user to approve a change the model proposed (schedule, todo, price watch, file names)."""

    def __init__(self, canvas: tk.Canvas, left: int, top: int, width: int, studio: Studio,
                 on_change: Callable[[], None] = lambda: None) -> None:
        self.canvas = canvas
        self.left, self.top, self.width = left, top, width
        self.studio = studio
        self.on_change = on_change  # the card came or went
        self.action: ConfirmableAction | None = None

    @property
    def visible(self) -> bool:
        return self.action is not None

    def show(self, action: ConfirmableAction, on_yes: Callable[[], None], on_no: Callable[[], None],
             on_details: Callable[[], None] | None = None) -> None:
        """on_details adds a "목록" button (file renames: the card shows one example of many)."""

        self.hide()
        self.action = action
        canvas, x1, y1 = self.canvas, self.left, self.top
        x2, y2 = x1 + self.width, y1 + HEIGHT
        points = [(x1, y1 + 9), (x2, y1), (x2, y2), (x1, y2)]
        self._shape(points, PAPER, 3, 4, (TAG,))
        canvas.create_text(x1 + 14, y1 + 24, anchor="w", text=action.heading, fill=GREY, font=(FONT, 9, "bold"), tags=TAG)
        room = self.width - 28
        canvas.create_text(x1 + 14, y1 + 46, anchor="w", text=fit(action.title, (FONT, 11, "bold"), room), fill=INK,
                           font=(FONT, 11, "bold"), tags=TAG)
        # add/done/rename/undo carry the assistant's colour; cancel/delete are inked black.
        safe = action.kind in ("add", "done", "rename", "undo")
        buttons = [(YES_LABELS.get(action.kind, "삭제"), "confirm_yes", on_yes, self.studio.spot if safe else INK),
                   ("취소", "confirm_no", on_no, PAPER)]
        if on_details is not None:
            buttons.append(("목록", "confirm_details", on_details, PAPER))
        x = x2 - 10
        for label, tag, command, fill in buttons:
            self._button(x - BUTTON_W, y2 - BUTTON_H - 8, label, fill, tag, command)
            x -= BUTTON_W + 6
        canvas.create_text(x1 + 14, y2 - 22, anchor="w", text=fit(action.when, (HEAD, 13), x - x1 - 18), fill=INK, font=(HEAD, 13), tags=TAG)
        canvas.tag_raise(TAG)
        self.on_change()

    def hide(self) -> None:
        shown, self.action = self.visible, None
        self.canvas.delete(TAG)
        if shown:
            self.on_change()

    def _shape(self, points: list[tuple[float, float]], fill: str, weight: float, halo: float, tags: tuple[str, ...]) -> None:
        canvas = self.canvas
        if not available():
            canvas.create_polygon(*flat(points), fill=fill, outline=INK, width=weight, tags=tags)
            return
        xs, ys = [x for x, _ in points], [y for _, y in points]
        left, top = int(min(xs)) - 6, int(min(ys)) - 6
        sheet = Sheet(left, top, max(xs) + 6, max(ys) + 6)
        if halo:
            sheet.line(points, PAPER, weight + halo * 2)
        sheet.fill(points, fill)
        sheet.line(points, INK, weight)
        hard = bool(self.studio.art and self.studio.art.hard_edges)
        photo = sheet.photo(canvas, hard)
        show(canvas, photo, left, top, tags)

    def _button(self, x: int, y: int, label: str, fill: str, tag: str, command: Callable[[], None]) -> None:
        canvas, points = self.canvas, box_points(x, y, x + BUTTON_W, y + BUTTON_H)
        normal, over = f"{tag}_normal", f"{tag}_over"
        self._shape(points, INK if fill != INK else PAPER, 2, 0, (TAG, tag, over))
        self._shape(points, fill, 2, 0, (TAG, tag, normal))
        text = canvas.create_text(x + BUTTON_W // 2, y + BUTTON_H // 2, text=label, font=(FONT, 10, "bold"),
                                  fill=PAPER if fill == INK else INK, tags=(TAG, tag))

        def look(top: str, color: str) -> None:
            canvas.tag_raise(top)
            canvas.tag_raise(text)
            canvas.itemconfigure(text, fill=color)

        canvas.tag_bind(tag, "<Button-1>", lambda _event: command())
        canvas.tag_bind(tag, "<Enter>", lambda _event: look(over, INK if fill == INK else PAPER))
        canvas.tag_bind(tag, "<Leave>", lambda _event: look(normal, PAPER if fill == INK else INK))
