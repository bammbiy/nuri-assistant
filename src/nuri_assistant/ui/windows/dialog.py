from __future__ import annotations

import queue
import threading
import tkinter as tk
from typing import Any
from collections.abc import Callable

from ..theme import BG, FONT, TEXT

POLL_MS = 100


class Dialog(tk.Toplevel):
    """Base of the small fixed-size windows: title, padded ``body`` with a heading, Escape to close.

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
        self.body = self._make_body()
        tk.Label(self.body, text=title, font=(FONT, 16, "bold"), bg=BG, fg=TEXT).pack(anchor="w")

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
