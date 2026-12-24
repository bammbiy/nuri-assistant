from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from ..theme import BG, CARD_LINE, DANGER, FONT, SUBTLE, TEXT, TODAY, button
from .dialog import Dialog


MAX_URLS = 3
HELP = (
    "구글 캘린더: 설정 → 내 캘린더의 설정 → 캘린더 통합 → 'iCal 형식의 비공개 주소'를 복사해 붙여 넣어요. "
    "이 주소는 비밀번호처럼 다뤄 주세요.\n.ics 파일 경로도 돼요."
)


class CalendarSettingsWindow(Dialog):
    """Calendar addresses (one per line, up to 3) with a button that loads them right away."""

    def __init__(
        self,
        master: tk.Misc,
        urls: list[str],
        on_save: Callable[[list[str]], None],
        sync_now: Callable[[list[str]], int],
    ) -> None:
        super().__init__(master, "캘린더 연결")
        self._on_save, self._sync_now = on_save, sync_now
        self._loading = False

        body = self.body
        tk.Label(body, text="캘린더의 일정을 읽어 와서 알림과 브리핑에 함께 보여 줘요.\n읽기만 하고 캘린더는 고치지 않아요.",
                 font=(FONT, 9), bg=BG, fg=SUBTLE, justify="left").pack(anchor="w", pady=(2, 12))
        self.text = tk.Text(body, width=52, height=4, font=(FONT, 10), bg="#ffffff", fg=TEXT, relief="flat",
                            highlightthickness=1, highlightbackground=CARD_LINE, highlightcolor=CARD_LINE, wrap="none")
        self.text.pack(fill="x")
        self.text.insert("1.0", "\n".join(urls))
        tk.Label(body, text=HELP, font=(FONT, 8), bg=BG, fg=SUBTLE, wraplength=380, justify="left").pack(anchor="w", pady=(6, 0))
        self.status = tk.Label(body, text="", font=(FONT, 9), bg=BG, fg=SUBTLE, anchor="w", wraplength=380, justify="left")
        self.status.pack(fill="x", pady=(10, 0))
        actions = tk.Frame(body, bg=BG)
        actions.pack(fill="x", pady=(8, 0))
        self.load_button = button(actions, "지금 불러오기", self._load, primary=False)
        self.load_button.pack(side="left")
        button(actions, "닫기", self.destroy, primary=False).pack(side="right")
        button(actions, "저장", self._save).pack(side="right", padx=6)

    def _urls(self) -> list[str]:
        lines = [line.strip() for line in self.text.get("1.0", "end").splitlines()]
        return [line for line in lines if line][:MAX_URLS]

    def _load(self) -> None:
        if self._loading:
            return
        urls = self._urls()
        if not urls:
            self.status.configure(text="주소나 파일 경로를 먼저 적어 주세요.", fg=DANGER)
            return
        self._loading = True
        self.status.configure(text="불러오는 중이에요...", fg=SUBTLE)
        self.run_in_background(lambda: self._sync_now(urls), self._loaded, self._failed)

    def _loaded(self, count: int) -> None:
        self._loading = False
        self.status.configure(text=f"일정 {count}개를 불러왔어요.", fg=TODAY)

    def _failed(self, exc: Exception) -> None:
        self._loading = False
        self.status.configure(text=str(exc) or "불러오지 못했어요.", fg=DANGER)

    def _save(self) -> None:
        self._on_save(self._urls())
        self.destroy()
