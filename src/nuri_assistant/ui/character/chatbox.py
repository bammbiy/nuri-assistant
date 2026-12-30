from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from ..theme import FONT, GREY, INK, PAPER, SOFT, SOFT_HOVER


TAG = "chat"
HEIGHT = 40
ENTRY_FONT = (FONT, 10)


def subject_particle(name: str) -> str:
    """'누리가' / '하은이' — pick 이/가 from the last syllable's final consonant."""

    last = name[-1:] if name else ""
    if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28:
        return f"{name}이"
    return f"{name}가"


class ChatBox:
    """Inked chat input drawn on the mascot canvas, shown only on demand."""

    def __init__(
        self,
        canvas: tk.Canvas,
        left: int,
        top: int,
        width: int,
        spot: str,
        on_send: Callable[[], None],
        on_menu: Callable[[int, int], None],
    ) -> None:
        self.canvas = canvas
        self.left, self.top, self.width = left, top, width
        self.spot = spot
        self.on_send = on_send
        self.on_menu = on_menu
        self.visible = False
        self.enabled = True
        self._hint = ""
        self._hint_on = False
        self._slide = 0

        right, bottom = left + width, top + HEIGHT
        cy = top + HEIGHT // 2
        canvas.create_rectangle(left - 3, top - 3, right + 3, bottom + 3, fill=PAPER, outline="", tags=TAG)  # reads on any wallpaper
        canvas.create_rectangle(left, top, right, bottom, fill=PAPER, outline=INK, width=2, tags=TAG)

        # Menu button (three dots) on the left.
        mx = left + 20
        self.menu_button = canvas.create_rectangle(mx - 13, cy - 13, mx + 13, cy + 13, fill=SOFT, outline="", tags=(TAG, "chat_menu"))
        for dx in (-6, 0, 6):
            canvas.create_rectangle(mx + dx - 1, cy - 1, mx + dx + 2, cy + 2, fill=INK, outline="", tags=(TAG, "chat_menu"))

        # Send button with a paper-plane arrow on the right.
        sx = right - 20
        self.send_button = canvas.create_rectangle(sx - 20, top, right, bottom, fill=spot, outline=INK, width=2, tags=(TAG, "chat_send"))
        canvas.create_polygon(sx - 7, cy - 7, sx + 8, cy, sx - 7, cy + 7, sx - 4, cy,
                              fill=INK, outline="", tags=(TAG, "chat_send"))

        self.entry = tk.Entry(
            canvas, relief="flat", bd=0, highlightthickness=0, font=ENTRY_FONT,
            bg=PAPER, fg=INK, insertbackground=INK, insertwidth=2,
            disabledbackground=PAPER, disabledforeground=GREY,
        )
        entry_left = mx + 20
        canvas.create_window(entry_left, cy, anchor="w", window=self.entry,
                             width=(sx - 26) - entry_left, height=24, tags=TAG)

        self.entry.bind("<Return>", lambda _event: self.on_send())
        self.entry.bind("<Escape>", lambda _event: self.canvas.focus_set())
        # Borderless windows do not always take focus on click (notably on X11).
        self.entry.bind("<Button-1>", lambda _event: self.focus())
        self.entry.bind("<FocusIn>", lambda _event: self._clear_hint())
        self.entry.bind("<FocusOut>", lambda _event: self._show_hint())
        canvas.tag_bind("chat_send", "<Button-1>", lambda _event: self.on_send())
        canvas.tag_bind("chat_menu", "<Button-1>", self._open_menu)
        canvas.tag_bind("chat_send", "<Enter>", lambda _event: self._hover(self.send_button, PAPER))
        canvas.tag_bind("chat_send", "<Leave>", lambda _event: self._hover(self.send_button, self.spot))
        canvas.tag_bind("chat_menu", "<Enter>", lambda _event: self._hover(self.menu_button, SOFT_HOVER))
        canvas.tag_bind("chat_menu", "<Leave>", lambda _event: self._hover(self.menu_button, SOFT))
        canvas.itemconfigure(TAG, state="hidden")

    def set_spot(self, spot: str) -> None:
        self.spot = spot
        if self.enabled:
            self.canvas.itemconfigure(self.send_button, fill=spot)

    def _hover(self, item: int, color: str) -> None:
        if item == self.send_button and not self.enabled:
            return
        self.canvas.itemconfigure(item, fill=color)

    def _open_menu(self, _event: tk.Event) -> None:
        x1, y1, _x2, _y2 = self.canvas.bbox(self.menu_button)
        self.on_menu(self.canvas.winfo_rootx() + x1, self.canvas.winfo_rooty() + y1)

    # ----- text and placeholder -------------------------------------------------

    def text(self) -> str:
        return "" if self._hint_on else self.entry.get()

    def clear(self) -> None:
        self.entry.delete(0, "end")
        if self.canvas.focus_get() is not self.entry:
            self._show_hint()

    def set_hint(self, hint: str) -> None:
        self._hint = hint
        if self._hint_on or not self.entry.get():
            self._show_hint()

    def _show_hint(self) -> None:
        if self.entry.get() and not self._hint_on:
            return
        state = self.entry.cget("state")
        self.entry.configure(state="normal")
        self.entry.delete(0, "end")
        self.entry.insert(0, self._hint)
        self.entry.configure(fg=GREY, state=state)
        self._hint_on = True

    def _clear_hint(self) -> None:
        # A FocusIn can arrive late, after the box was disabled for a reply; a disabled
        # Entry ignores delete(), so only clear while enabled or the flag goes out of sync.
        if self._hint_on and self.enabled:
            self.entry.delete(0, "end")
            self.entry.configure(fg=INK)
            self._hint_on = False

    def focused(self) -> bool:
        try:
            return self.canvas.focus_get() is self.entry
        except (KeyError, tk.TclError):  # focus on a Tk-internal window, e.g. a Combobox dropdown
            return False

    def focus(self) -> None:
        self.show()
        if self.enabled:
            # Clear the hint now: FocusIn arrives later and must not wipe fresh typing.
            self._clear_hint()
            self.entry.focus_force()

    def set_enabled(self, enabled: bool, hint: str) -> None:
        self.enabled = enabled
        self.canvas.itemconfigure(self.send_button, fill=self.spot if enabled else SOFT)
        if not enabled:
            self.canvas.focus_set()
        self.entry.configure(state="normal" if enabled else "disabled")
        self.set_hint(hint)

    # ----- show / hide ------------------------------------------------------------

    def contains(self, x: int, y: int, margin: int = 6) -> bool:
        return (
            self.visible
            and self.left - margin <= x <= self.left + self.width + margin
            and self.top - margin <= y <= self.top + HEIGHT + margin
        )

    def show(self) -> None:
        if self.visible:
            return
        self.visible = True
        self.canvas.itemconfigure(TAG, state="normal")
        self.canvas.tag_raise(TAG)
        # Slide up a few pixels as it appears.
        self.canvas.move(TAG, 0, 8 - self._slide)
        self._slide = 8
        self._step_slide()

    def _step_slide(self) -> None:
        if self._slide <= 0 or not self.visible:
            return
        step = min(2, self._slide)
        self.canvas.move(TAG, 0, -step)
        self._slide -= step
        self.canvas.after(16, self._step_slide)

    def hide(self) -> None:
        if not self.visible:
            return
        self.visible = False
        if self.focused():
            self.canvas.focus_set()
        self.canvas.itemconfigure(TAG, state="hidden")
