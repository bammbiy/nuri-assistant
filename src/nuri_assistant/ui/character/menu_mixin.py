"""The right-click menu: settings windows, the character picker, name/model questions, log and memory.

Mixed into ``MascotApp``; relies on its settings, ``_update_settings``, stores and ``say``.
"""

from __future__ import annotations

import random
import sys
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, simpledialog

from ... import autostart
from ...companion import PERSONAS, OllamaClient, check_setup
from ...games import window_programs
from ...voice import VoicevoxClient
from ..classic.assistant import AssistantWindow
from ..classic.desktop import NuriAssistantApp
from ..windows.ai_settings import AISettingsWindow
from ..windows.conversation_log import ConversationLogWindow
from ..windows.focus_dialog import FocusDialog
from ..windows.games import GameWindow
from ..windows.memos import MemoWindow
from ..windows.price_settings import PriceSettingsWindow
from ..windows.privacy import PrivacyWindow
from ..windows.rename_settings import RenameSettingsWindow
from ..windows.routine_settings import RoutineSettingsWindow
from ..windows.schedule import ScheduleWindow
from ..windows.setup_check import SetupCheckWindow
from ..windows.todo import TodoWindow
from .picker import CharacterPicker
from .timing import BRIEFING_DELAY_MS, HELD_NOTICE_DELAY_MS, HELD_NOTICE_GAP_MS


class MenuMixin:
    """The character's right-click menu and the commands behind it."""

    def _build_menu(self) -> None:
        self.full_var = tk.BooleanVar(value=self.full_mode)
        self.animated_var = tk.BooleanVar(value=self.settings.animated)
        self.sharp_var = tk.BooleanVar(value=self.settings.sharp_display)
        self.autostart_var = tk.BooleanVar(value=self._autostart_enabled())
        self.menu = tk.Menu(self, tearoff=False)
        command, check, line = self.menu.add_command, self.menu.add_checkbutton, self.menu.add_separator

        command(label="비서 선택…", command=self.open_picker)
        check(label="전신으로 보기", variable=self.full_var,
              command=lambda: self.set_display_mode("full" if self.full_var.get() else "bust"))
        check(label="움직이는 그림", variable=self.animated_var, command=self.toggle_animated)
        check(label="선명하게 보기 (고배율 화면)", variable=self.sharp_var, command=self.toggle_sharp)
        command(label="내 이름 설정", command=self.ask_user_name)
        command(label="AI 설정…", command=self.open_ai_settings)
        command(label="준비 확인…", command=self.open_setup_check)
        line()
        command(label="일정 보기", command=lambda: ScheduleWindow(self, self.schedule))
        command(label="캘린더 연결…", command=self.open_calendar_settings)
        command(label="오늘 일정 브리핑", command=lambda: self.brief_today(force=True))
        command(label="오늘 하루 정리", command=lambda: self.wrap_up(force=True))
        command(label="할 일", command=lambda: TodoWindow(self, self.todos))
        command(label="집중 타이머…", command=self.open_focus_dialog)
        command(label="최저가 알림", command=self.open_price_window)
        line()
        command(label="가격 알림 설정…", command=self.open_price_settings)
        command(label="음성 설정…", command=self.open_voice_settings)
        command(label="생활 알림 설정…", command=self.open_routine_settings)
        check(label="윈도우 시작할 때 켜기", variable=self.autostart_var, command=self._toggle_autostart,
              state="normal" if autostart.supported() else "disabled")
        line()
        command(label="대화 기록 보기", command=self.show_log)
        command(label="기억 수첩", command=lambda: MemoWindow(self, self.memos))
        command(label="게임 기록", command=lambda: GameWindow(self, self.games, window_programs))
        command(label="우리 사이", command=self.show_closeness)
        command(label="개인정보 안내", command=lambda: PrivacyWindow(self))
        command(label="오늘의 운세", command=self.tell_fortune)
        command(label="이 캐릭터의 기억 지우기", command=self.clear_memory)
        command(label="처음 상태로 되돌리기…", command=self.start_over)
        line()
        command(label="파일 정리 도구", command=lambda: NuriAssistantApp(self, history=self.history))
        command(label="파일 정리 설정…", command=lambda: RenameSettingsWindow(self, self.settings, self._update_settings))
        command(label="파일/구매 비서", command=lambda: AssistantWindow(self, self.history))
        line()
        command(label="종료", command=self.quit_app)

    @staticmethod
    def _bring_to_front(window: tk.Toplevel | None) -> bool:
        """For windows opened once at a time: raise the one that is already open. False if there is none."""

        try:
            if window is None or not window.winfo_exists():
                return False
            window.deiconify()
            window.lift()
        except tk.TclError:
            return False
        return True

    def open_ai_settings(self) -> None:
        def save(**changes: object) -> None:
            self._update_settings(**changes)
            threading.Thread(target=self._check_model, daemon=True).start()

        AISettingsWindow(self, self.settings, lambda: OllamaClient(self.settings.ollama_url).list_models(), save)

    def open_setup_check(self) -> None:
        if self._bring_to_front(self._setup_check_window):
            return

        def voice_ok() -> bool:
            VoicevoxClient(self.settings.voice_url).voices()  # lightest existing call; raises when the engine is down
            return True

        def run_check():
            return check_setup(self.settings, OllamaClient(self.settings.ollama_url, timeout=5), voice_ok)

        self._setup_check_window = SetupCheckWindow(
            self, run_check, lambda: OllamaClient(self.settings.ollama_url).pull(self.settings.model), self.settings.model)

    def open_focus_dialog(self) -> None:
        running = self.focus_timer.state(datetime.now()).phase is not None
        FocusDialog(self, running, self.start_focus, self._stop_timer)

    def open_routine_settings(self) -> None:
        def save(**changes: object) -> None:
            self._update_settings(**changes)
            self.presence.configure(self.settings.away_minutes, self.settings.break_reminder_minutes,
                                    self.settings.water_reminder_minutes)
            self.chatter.set_level(self.settings.chatter)

        RoutineSettingsWindow(self, self.settings, save)

    def open_price_settings(self) -> None:
        def save(**changes: object) -> None:
            self._update_settings(**changes)
            self.check_prices_now()

        PriceSettingsWindow(self, self.settings, save)

    # ----- menu actions -----------------------------------------------------------

    def open_picker(self, startup: bool = False) -> None:
        if self.busy:
            return

        def picked(persona_id: str, remember: bool) -> None:
            if startup:
                self._reveal()  # first, so a later error cannot leave the app invisible
            self._update_settings(pick_on_start=not remember)
            if startup or persona_id != self.persona.id:
                self.switch_persona(persona_id)
            if startup:
                self.after(BRIEFING_DELAY_MS, self.brief_today)
                for index, (message, expression) in enumerate(self._held_notices):
                    self.after(HELD_NOTICE_DELAY_MS + index * HELD_NOTICE_GAP_MS, lambda m=message, e=expression: self.say(m, e))
                self._held_notices.clear()
                if self._setup_held:
                    self.after(HELD_NOTICE_DELAY_MS, self._on_setup_needed)

        try:
            CharacterPicker(self, list(PERSONAS.values()), self.persona.id, picked, remember=not self.settings.pick_on_start)
        except Exception:  # noqa: BLE001 - start with the last character instead of staying hidden
            self.report_callback_exception(*sys.exc_info())
            if startup:
                picked(self.persona.id, not self.settings.pick_on_start)

    def switch_persona(self, persona_id: str) -> None:
        if self.busy:
            return
        self._update_settings(persona_id=persona_id)
        self.chat.set_hint(self._idle_hint())
        self.expression = "neutral"
        self._render_character()
        self.talk(random.choice(self.persona.greetings), "happy")
        self.act("bow")

    def toggle_animated(self) -> None:
        on = bool(self.animated_var.get())
        self._update_settings(animated=on)
        if not on:
            self.say("이제 가만히 있을게요. PC가 조금 가벼워져요.", "neutral")
        elif self.settings.light_mode:
            self.say("가벼운 모드라 지금은 가만히 있어요. AI 설정에서 끌 수 있어요.", "neutral")
        elif self.full_mode:
            self.say("전신으로 볼 때는 가만히 있어요. 상반신으로 바꾸면 움직여요.", "neutral")
        elif self._actor is None:
            self.say("이 그림은 움직일 수 없어요. 개인 그림이거나 Pillow가 없어서 그래요.", "sad")
        else:
            self.say("다시 움직일게요!", "happy")

    def toggle_sharp(self) -> None:
        on = bool(self.sharp_var.get())
        self._update_settings(sharp_display=on)
        if on:
            self.say("다음에 켤 때부터 선명하게 보여요. 화면 배율이 125%·150%면 그림이 또렷해지는 대신 조금 작아져요.")
        else:
            self.say("다음에 켤 때부터 예전처럼 보여요.")

    def ask_user_name(self) -> None:
        name = simpledialog.askstring("내 이름", "캐릭터가 알고 있을 이름을 입력하세요.", initialvalue=self.settings.user_name, parent=self)
        if name is not None:
            self._update_settings(user_name=name.strip())
            self.say("이름, 기억해 둘게요." if name.strip() else "알겠어요.", "happy")

    def show_log(self) -> None:
        ConversationLogWindow(self, self.store, self.persona)

    def clear_memory(self) -> None:
        if messagebox.askyesno("기억 지우기", f"{self.persona.name}와의 대화 기록을 모두 지울까요?", parent=self):
            self.store.clear(self.persona.id)
            self.say("...처음 뵙겠습니다?", "surprised")

    def start_over(self) -> None:
        """Empty the lists after a question; she still remembers the user."""

        if self.busy:
            self.say("대답을 마친 뒤에 다시 눌러 주세요.", "neutral")
            return
        if not messagebox.askyesno(
                "처음 상태로 되돌리기",
                "아래 목록을 모두 비울까요? 비운 것은 되살릴 수 없어요.\n\n"
                "비우는 것: 일정, 할 일, 최저가 알림, 집중 기록, 게임 기록(직접 추가한 게임 포함)\n"
                "남기는 것: 대화 기록, 기억 수첩, 친밀도, 내 이름, 설정, 연결한 캘린더의 일정",
                icon="warning", default="no", parent=self):
            return
        self._clear_lists()
        # Cards still waiting may be about something that is gone now.
        self.toolbox.take_pending()
        self.pending_actions = []
        self._close_rename_preview()
        self._show_next_card()
        for window in self.winfo_children():
            if isinstance(window, tk.Toplevel) and hasattr(window, "refresh"):
                window.refresh()
        message = "목록을 모두 비웠어요. 우리가 나눈 이야기는 그대로 기억하고 있어요."
        self.companion.note(message)  # in the conversation too, or the model would go on about old events
        self.say(message, "happy")

    @staticmethod
    def _autostart_enabled() -> bool:
        try:
            return autostart.supported() and autostart.is_enabled()
        except OSError:
            return False

    def _toggle_autostart(self) -> None:
        on = self.autostart_var.get()
        try:
            autostart.set_enabled(on)
        except OSError as exc:
            self.autostart_var.set(not on)
            self.say(f"시작 프로그램 설정을 바꾸지 못했어요.\n{exc}", "sad")
            return
        self.say("이제 윈도우를 켜면 저도 같이 켜져요." if on else "윈도우를 켤 때 저절로 켜지지 않게 했어요.", "happy")
