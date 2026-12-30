from __future__ import annotations

import queue
import threading
import tkinter as tk
from typing import Any
from collections.abc import Callable

from ..ink import Sheet, available, flat, show
from ..studio import studio_of
from ..theme import BG, HEAD, INK, PAPER

POLL_MS = 100
BAND = 68  # height of the inked title band


class Dialog(tk.Toplevel):
    """Base of the small fixed-size windows: inked title band with her face, padded ``body``, Escape to close.

    Settings are read, not watched: no slants or patterns below the band.

    Slow work (network, Ollama) goes through ``run_in_background``: worker threads must not
    touch Tk, so results travel through a queue that is polled only while something is running.
    """

    def __init__(self, master: tk.Misc, title: str) -> None:
        super().__init__(master)
        self.title(title)
        self.configure(bg=BG)
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.bind("<Escape>", lambda _event: self.destroy())
        self._calls: queue.Queue[tuple[Callable[..., None], tuple]] = queue.Queue()
        self._running = 0
        self._poll_id: str | None = None
        self.band = tk.Canvas(self, height=BAND, width=1, bg=BG, highlightthickness=0, bd=0)
        self.band.pack(fill="x")
        self.band.bind("<Configure>", lambda event: self._draw_band(title, event.width))
        self.body = self._make_body()

    def _draw_band(self, title: str, width: int) -> None:
        band, studio = self.band, studio_of(self)
        band.delete("all")
        shape = [(-4, -4), (width + 4, -4), (width + 4, BAND - 12), (-4, BAND - 2)]
        if available():
            sheet = Sheet(0, 0, width, BAND)
            sheet.fill(shape, INK)
            picture = studio.face_picture("happy", 0.4)
            if picture is not None:
                inner = Sheet(0, 0, width, BAND)
                inner.picture(picture, width - 62 - 205 * 0.4, 31 - 188 * 0.4)
                sheet.clipped(shape, inner)
            photo = sheet.photo(band)
            show(band, photo, 0, 0)
        else:
            band.create_polygon(*flat(shape), fill=INK, outline="")
        band.create_text(24, BAND // 2 - 4, text=title, anchor="w", font=(HEAD, 18), fill=PAPER)

    def _make_body(self) -> tk.Frame:
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=20)
        return body

    # ----- background work ------------------------------------------------------------

    def run_in_background(self, work: Callable[[], Any], on_done: Callable[[Any], None],
                          on_error: Callable[[Exception], None]) -> None:
        """Run ``work`` on a thread; one of the callbacks gets its result on the Tk thread.

        Neither is called once the window is closed.
        """

        def worker() -> None:
            try:
                result = work()
            except Exception as exc:  # noqa: BLE001 - handed to the window to show
                self.call_soon(self._finish, on_error, exc)
            else:
                self.call_soon(self._finish, on_done, result)

        self._running += 1
        threading.Thread(target=worker, daemon=True).start()
        if self._poll_id is None:
            self._poll_id = self.after(POLL_MS, self._poll)

    def call_soon(self, callback: Callable[..., None], *args: Any) -> None:
        """Have ``callback`` run on the Tk thread. Safe to call from ``work`` (progress reports)."""

        self._calls.put((callback, args))

    def _finish(self, callback: Callable[[Any], None], value: Any) -> None:
        self._running -= 1
        callback(value)

    def _poll(self) -> None:
        self._poll_id = None
        try:
            while self.winfo_exists():
                callback, args = self._calls.get_nowait()
                callback(*args)
        except queue.Empty:
            pass
        finally:
            if self._running and self._poll_id is None and self.winfo_exists():
                self._poll_id = self.after(POLL_MS, self._poll)

    def destroy(self) -> None:
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
            self._poll_id = None
        super().destroy()
