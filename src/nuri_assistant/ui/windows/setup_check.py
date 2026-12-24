from __future__ import annotations

import tkinter as tk
import webbrowser
from collections.abc import Callable, Iterator

from ...companion import Step, ready
from ..theme import BG, DANGER, FONT, SUBTLE, TEXT, TODAY, button
from .dialog import Dialog


DOWNLOAD_URL = "https://ollama.com/download"
GRAY = SUBTLE


class SetupCheckWindow(Dialog):
    """Step-by-step readiness list (Ollama, model, voice) with a button that downloads the model."""

    def __init__(
        self,
        master: tk.Misc,
        run_check: Callable[[], list[Step]],
        pull: Callable[[], Iterator[tuple[str, int | None]]],
        model: str,
    ) -> None:
        super().__init__(master, "준비 확인")
        self._run_check, self._pull, self.model = run_check, pull, model
        self._steps: list[Step] | None = None
        self._checking = False
        self._pulling = False
        self._progress = ""
        self._error = ""

        body = self.body
        tk.Label(body, text="대화에 필요한 것들이 준비됐는지 살펴봐요.", font=(FONT, 9), bg=BG, fg=SUBTLE).pack(anchor="w", pady=(2, 14))
        self.list_frame = tk.Frame(body, bg=BG, width=380, height=170)
        self.list_frame.pack(fill="x")
        self.list_frame.pack_propagate(False)
        self.status = tk.Label(body, text="", font=(FONT, 9), bg=BG, fg=SUBTLE, anchor="w", wraplength=380, justify="left")
        self.status.pack(fill="x", pady=(10, 0))
        self.actions = tk.Frame(body, bg=BG)
        self.actions.pack(fill="x", pady=(8, 0))

        self._render()
        self.recheck()

    # ----- checking and downloading (both off the Tk thread) ----------------------------

    def recheck(self) -> None:
        if self._checking:
            return
        self._checking = True
        self.run_in_background(self._run_check, self._checked, self._check_failed)
        self._render()

    def _checked(self, steps: list[Step]) -> None:
        self._steps, self._checking = steps, False
        self._render()

    def _check_failed(self, exc: Exception) -> None:
        self._steps, self._checking, self._error = None, False, str(exc)
        self._render()

    def _start_pull(self) -> None:
        if self._pulling:
            return
        self._pulling = True
        self._error = ""
        self._progress = "받는 중…"
        self.run_in_background(self._pull_model, self._pulled, self._pull_failed)
        self._render()

    def _pull_model(self) -> None:
        for status, percent in self._pull():
            self.call_soon(self._show_progress, f"받는 중… {percent}%" if percent is not None else status)

    def _show_progress(self, text: str) -> None:
        self._progress = text  # for the next full redraw; the label alone is enough for each step
        self.status.configure(text=text)

    def _pulled(self, _result: None) -> None:
        self._pulling = False
        self._checking = False
        self.recheck()

    def _pull_failed(self, exc: Exception) -> None:
        self._pulling, self._error = False, str(exc)
        self._render()

    # ----- drawing ----------------------------------------------------------------------

    def _render(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()
        for child in self.actions.winfo_children():
            child.destroy()
        steps = self._steps or []
        if self._steps is None:
            tk.Label(self.list_frame, text="확인하는 중이에요..." if self._checking else "아직 확인하지 않았어요.",
                     font=(FONT, 9), bg=BG, fg=SUBTLE).pack(anchor="w")
        for step in steps:
            self._draw_step(step)

        by_key = {step.key: step for step in steps}
        if self._pulling:
            self.status.configure(text=self._progress, fg=SUBTLE)
        elif self._error:
            self.status.configure(text=self._error, fg=DANGER)
        elif self._steps is not None and ready(steps):
            self.status.configure(text="준비 끝! 이제 말을 걸어 보세요.", fg=TODAY)
        else:
            self.status.configure(text="", fg=SUBTLE)

        if self._steps is not None and not self._pulling:
            if "ollama" in by_key and not by_key["ollama"].ok:
                button(self.actions, "Ollama 설치 페이지 열기", lambda: webbrowser.open(DOWNLOAD_URL)).pack(side="left")
            elif "model" in by_key and not by_key["model"].ok:
                button(self.actions, "모델 받기", self._start_pull).pack(side="left")
        button(self.actions, "닫기", self.destroy, primary=False).pack(side="right")
        if not self._pulling:
            button(self.actions, "다시 확인", self.recheck, primary=False).pack(side="right", padx=6)

    def _draw_step(self, step: Step) -> None:
        color = TODAY if step.ok else (GRAY if step.optional else DANGER)
        row = tk.Frame(self.list_frame, bg=BG)
        row.pack(fill="x", pady=(0, 8))
        dot = tk.Canvas(row, width=16, height=16, bg=BG, highlightthickness=0)
        dot.create_oval(2, 2, 14, 14, fill=color, outline=color)
        dot.grid(row=0, column=0, sticky="n", pady=(3, 0))
        tk.Label(row, text=step.title, font=(FONT, 10, "bold"), bg=BG, fg=TEXT, anchor="w").grid(row=0, column=1, sticky="w", padx=(8, 0))
        tk.Label(row, text=step.detail, font=(FONT, 9), bg=BG, fg=SUBTLE, anchor="w", wraplength=350, justify="left").grid(
            row=1, column=1, sticky="w", padx=(8, 0))
