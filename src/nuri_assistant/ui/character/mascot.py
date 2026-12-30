"""The character window: owns the state, the stores and the event queue, and starts everything.

What the character does lives in the mixins next to this file, one per topic.
"""

from __future__ import annotations

import queue
import random
import sys
import tempfile
import threading
import time
import tkinter as tk
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from collections.abc import Callable

from ...companion import Companion, ConfirmableAction, OllamaClient, get_persona, load_settings, save_settings
from ...crashlog import log_exception
from ...games import Game, TipPicker
from ...paths import APP_DIR, ASSETS_DIR, SETTINGS_PATH, USER_CHARACTERS
from ...pcwatch import DownloadNudge
from ...presence import ClickCombo, IdleChatter, PatDetector, PresenceTracker
from ...services import Services
from ...voice import VoiceSpeaker, VoicevoxClient
from ..studio import Studio
from ..theme import apply_default_fonts, set_spot
from ..windows.calendar_settings import CalendarSettingsWindow
from ..windows.rename_preview import RenamePreviewWindow
from ..windows.setup_check import SetupCheckWindow
from .art import CharacterArt
from .calendar_mixin import CalendarMixin
from .card_mixin import CardMixin
from .character_mixin import CharacterMixin
from .chatbox import ChatBox
from .confirm_card import HEIGHT as CARD_HEIGHT, ConfirmCard
from .conversation_mixin import ConversationMixin
from .game_mixin import GameMixin
from .menu_mixin import MenuMixin
from .price_mixin import PriceMixin
from .puppet_mixin import PuppetMixin
from .routine_mixin import RoutineMixin
from .speech_bubble import SpeechBubble
from .timer_mixin import TimerMixin
from .timing import (
    BRIEFING_DELAY_MS, CALENDAR_FIRST_MS, CALENDAR_POLL_MS, CANVAS_HEIGHT, CHAR_TOP, CHATTER_POLL_MS, CLIPBOARD_GAP_S, EDGE,
    CLIPBOARD_POLL_MS, DOWNLOADS_POLL_MS, EVENT_POLL_MS, FALLBACK_BG, FIRST_BLINK_MS, FIRST_PRICE_CHECK_MS,
    FIRST_REMINDER_CHECK_MS, FULL_EXTRA, GAME_POLL_MS, GLANCE_GAP_S, KEEP_ON_TOP_MS, LIGHT_HISTORY, MAX_FACTS, POINTER_POLL_MS,
    PRESENCE_POLL_MS, PRIVACY_DELAY_MS, PUPPET_REST_MS, REMINDER_POLL_MS, ROUTINE_POLL_MS, TIMER_TICK_MS,
    TRANSPARENT_KEY, WIDTH,
)
from .voice_mixin import VoiceMixin
from .watch_mixin import WatchMixin
from .window_mixin import WindowMixin


class MascotApp(CharacterMixin, ConversationMixin, CardMixin, WindowMixin, RoutineMixin, WatchMixin, TimerMixin,
                VoiceMixin, PriceMixin, CalendarMixin, PuppetMixin, GameMixin, MenuMixin, tk.Tk):
    """Desktop companion: an always-on-top character that chats through a local model."""

    def __init__(self, app_dir: Path = APP_DIR, with_windows: bool = False) -> None:
        super().__init__()
        apply_default_fonts(self)
        self.settings_path = app_dir / SETTINGS_PATH.name
        self.settings = load_settings(self.settings_path)
        self.events: queue.Queue[tuple] = queue.Queue()  # ("kind", *values) from worker threads
        self._init_services(app_dir)
        self._init_state()
        self._init_puppet()

        self._setup_window()
        self._build()
        self._place_window()
        self._render_character()
        self._greet(with_windows)
        self._start_loops()
        threading.Thread(target=self._check_model, args=(not with_windows,), daemon=True).start()

    # ----- start-up ---------------------------------------------------------------

    def _init_services(self, app_dir: Path) -> None:
        services = Services(app_dir, lambda: self.settings)
        # Short names for what the windows, reminders and menus use.
        self.store, self.schedule, self.todos = services.store, services.schedule, services.todos
        self.watches, self.price_checker = services.watches, services.price_checker
        self.focus_timer, self.toolbox, self.history = services.focus_timer, services.toolbox, services.history
        self.focus_log, self.affection, self.memos = services.focus_log, services.affection, services.memos
        self.games, self.game_tracker = services.games, services.game_tracker
        self._price_sources, self._clear_lists = services.price_sources, services.clear_lists
        self.voice = VoiceSpeaker(
            client=lambda: VoicevoxClient(self.settings.voice_url),
            translate=self._to_japanese,
            on_start=lambda: self.events.put(("voice", True)),
            on_end=lambda: self.events.put(("voice", False)),
            on_error=lambda message: self.events.put(("voice_error", message)),
            on_mouth=lambda line: self.events.put(("mouth", time.monotonic(), line)),
        )
        self.art = CharacterArt(self, app_dir / USER_CHARACTERS.name, ASSETS_DIR, hard_edges=sys.platform == "win32")
        self.studio = self._make_studio()
        self.companion = self._make_companion()

    def _init_state(self) -> None:
        """Everything the mixins keep between calls."""

        settings, now = self.settings, time.monotonic()
        # Character
        self.expression = "neutral"
        self.full_mode = settings.display_mode == "full"
        self.extra = FULL_EXTRA if self.full_mode else 0
        self.head_top = CHAR_TOP + self.extra
        self.talking = self.mouth_open = self.blinking = False
        self._relax_token = 0
        # Conversation and voice
        self.busy = False
        self.pending_actions: list[ConfirmableAction] = []
        self._ja_cache: dict[str, str] = {}
        self._voice_playing = False
        self._voice_error_shown = False
        # Windows opened one at a time, and what waits until the character picker is closed
        self._setup_check_window: SetupCheckWindow | None = None
        self._calendar_window: CalendarSettingsWindow | None = None
        self._preview_window: RenamePreviewWindow | None = None
        self._held_notices: list[tuple[str, str]] = []
        self._setup_held = False
        # Pointer and screen
        self.pat, self.combo = PatDetector(), ClickCombo()
        self._drag_start: tuple[int, int, int, int] | None = None
        self._dragged = False
        self._last_hover = 0.0
        self._fullscreen = False
        # Lines the app says by itself
        self.chatter = IdleChatter(settings.chatter)
        self.chatter.reset(datetime.now())
        self.presence = PresenceTracker(settings.away_minutes, settings.break_reminder_minutes, settings.water_reminder_minutes)
        self.downloads_nudge = DownloadNudge(settings.downloads_threshold)
        self.game_tips = TipPicker()
        self._game_notice: tuple[str, Game, int, float] | None = None  # line waiting for a good moment
        self._next_glance = now + random.uniform(*GLANCE_GAP_S)
        self._last_routine_line = now  # start-up greeting counts as one
        self._last_clip: str | None = None
        self._last_clip_offer = float(-CLIPBOARD_GAP_S)
        # Background work under way
        self._price_checking = False
        self._calendar_syncing = False
        self._reporting_error = False

    def _greet(self, with_windows: bool) -> None:
        if self.settings.pick_on_start and not with_windows:  # started with Windows: no picker in the way
            self.withdraw()
            self.after(10, lambda: self.open_picker(startup=True))
        else:
            # Right after Windows starts, VOICEVOX is usually not up yet: greet in the bubble only.
            (self.say if with_windows else self.talk)(random.choice(self.persona.greetings), "happy")
            self.act("bow")
            self.after(BRIEFING_DELAY_MS, self.brief_today)
        if not self.settings.first_met:
            self._update_settings(first_met=datetime.now().date().isoformat())
        if not self.settings.privacy_shown:
            self.after(PRIVACY_DELAY_MS, self._first_privacy_notice)

    def _start_loops(self) -> None:
        self._every(EVENT_POLL_MS, self._drain_events)
        self._every(POINTER_POLL_MS, self._update_hover)
        self._every(KEEP_ON_TOP_MS, self._stay_visible)
        self._every(TIMER_TICK_MS, self._timer_step)
        self._every(REMINDER_POLL_MS, self._remind_due, first=FIRST_REMINDER_CHECK_MS)
        self._every(PRESENCE_POLL_MS, self._presence_step)
        self._every(GAME_POLL_MS, self._game_step)
        self._every(ROUTINE_POLL_MS, self._routine_step)
        self._every(CHATTER_POLL_MS, self._chatter_step)
        self._every(DOWNLOADS_POLL_MS, self._downloads_step)
        self._every(CLIPBOARD_POLL_MS, self._clipboard_step)
        self._every(CALENDAR_POLL_MS, self._calendar_step, first=CALENDAR_FIRST_MS)
        self._every(self._price_check_gap, self.check_prices_now, first=FIRST_PRICE_CHECK_MS)
        # These two choose their own next delay.
        self.after(FIRST_BLINK_MS, self._blink)
        self.after(PUPPET_REST_MS, self._puppet_loop)

    def _every(self, gap: int | Callable[[], int], step: Callable[[], None], first: int | None = None) -> None:
        """Call ``step`` every ``gap`` ms (looked up each round if callable), the first time after ``first``.

        The next round is booked even when a step fails, so one error cannot freeze the character.
        """

        def next_gap() -> int:
            return gap() if callable(gap) else gap

        def run() -> None:
            try:
                step()
            finally:
                self.after(next_gap(), run)

        self.after(next_gap() if first is None else first, run)

    # ----- errors -----------------------------------------------------------------

    def report_callback_exception(self, exc_type, value, tb) -> None:
        """Errors inside Tk callbacks: log them and make sure the user still has a window.

        Tk's default prints to stderr (invisible without a console) and leaves a withdrawn
        window hidden, which looks exactly like "the app does not start".
        """

        path = log_exception(exc_type, value, tb)
        if self._reporting_error:
            return
        self._reporting_error = True
        try:
            if self.state() == "withdrawn":
                self._reveal()
            where = f"\n기록: {path}" if path else ""
            self.say(f"앗, 오류가 났어요.\n{value!r}{where}", "sad")
        except Exception as exc:  # noqa: BLE001 - reporting must never raise
            log_exception(type(exc), exc, exc.__traceback__)
        finally:
            self._reporting_error = False

    def _reveal(self) -> None:
        # Borderless windows need the flag re-applied after being withdrawn (Windows).
        self.overrideredirect(True)
        self.deiconify()
        self.attributes("-topmost", True)

    # ----- settings and companion ---------------------------------------------------

    @property
    def persona(self):
        return self.companion.persona

    def _make_companion(self) -> Companion:
        settings = self.settings
        return Companion(
            persona=get_persona(settings.persona_id),
            client=OllamaClient(settings.ollama_url),
            store=self.store,
            model=settings.model,
            user_name=settings.user_name,
            history_limit=min(settings.history_limit, LIGHT_HISTORY) if settings.light_mode else settings.history_limit,
            tools=self.toolbox,
            voice=self._voice_on(),
            context=self._companion_context,
        )

    def _make_studio(self) -> Studio:
        """How this assistant's windows and balloons are drawn; light mode and still pictures do not animate."""

        settings = self.settings
        studio = Studio(self, settings.persona_id, self.art, lively=settings.animated and not settings.light_mode)
        set_spot(studio.spot)
        return studio

    def _voice_on(self) -> bool:
        return self.settings.voice_enabled and not self.settings.light_mode

    def _companion_context(self) -> tuple[str, tuple[str, ...]]:
        """Closeness name and remembered facts for the system prompt (read on the worker thread; SQLite only)."""

        return self.affection.level(self.settings.persona_id)[1], tuple(memo.text for memo in self.memos.all()[-MAX_FACTS:])

    def _update_settings(self, **changes: object) -> None:
        self.settings = replace(self.settings, **changes)
        save_settings(self.settings_path, self.settings)
        if all(key.startswith("last_") for key in changes):
            return  # bookkeeping only (hourly chime etc.): keep the companion and what it learned about tools
        self.companion = self._make_companion()
        if changes.keys() & {"animated", "light_mode", "persona_id"}:
            self.studio = self.bubble.studio = self.card.studio = self._make_studio()
            self.chat.set_spot(self.studio.spot)
            self._render_character()

    # ----- window -----------------------------------------------------------------

    def _setup_window(self) -> None:
        self.title("Nuri Assistant")
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.bg = FALLBACK_BG
        if sys.platform == "win32":
            self.bg = TRANSPARENT_KEY
            self.attributes("-transparentcolor", TRANSPARENT_KEY)
        elif sys.platform == "darwin":
            self.bg = "systemTransparent"
            self.attributes("-transparent", True)
        self.configure(bg=self.bg)

    def _build(self) -> None:
        self.canvas = tk.Canvas(self, width=WIDTH, height=CANVAS_HEIGHT + self.extra, bg=self.bg, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.bubble = SpeechBubble(self.canvas, WIDTH, self.studio)
        self.canvas.tag_bind("character", "<ButtonPress-1>", self._on_press)
        self.canvas.tag_bind("character", "<B1-Motion>", self._on_drag)
        self.canvas.tag_bind("character", "<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion, add="+")
        self.canvas.tag_bind("bubble", "<Button-1>", lambda _event: self._bubble_clicked())
        self.canvas.bind("<Button-3>", self._show_menu)
        if sys.platform == "darwin":
            self.canvas.bind("<Button-2>", self._show_menu)

        self.chat = ChatBox(
            self.canvas, EDGE, self.char_bottom + 6, WIDTH - 2 * EDGE, self.studio.spot,
            on_send=self.send,
            on_menu=lambda x, y: self.menu.tk_popup(x, y),
        )
        self.chat.set_hint(self._idle_hint())
        # Confirm cards sit over the character's chest, just above the chat box.
        self.card = ConfirmCard(self.canvas, EDGE, self.char_bottom - CARD_HEIGHT - 4, WIDTH - 2 * EDGE, self.studio,
                                on_change=self._render_character)
        self._build_menu()

    # ----- events from worker threads ----------------------------------------------

    def _drain_events(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                return
            try:
                self._handle_event(*event)
            except Exception:  # noqa: BLE001 - one bad event must not stop the loop
                self.report_callback_exception(*sys.exc_info())
                if event[0] in ("done", "error"):
                    self.talking = False
                    self._set_busy(False)

    def _handle_event(self, kind: str, *values) -> None:
        # Event tuples are ("kind", *values), put on self.events by worker threads.
        handler = {
            "update": self._on_update,
            "done": self._on_done,
            "error": self._on_error,
            "voice": self._on_voice,
            "voice_error": self._on_voice_error,
            "mouth": self._on_mouth,
            "prices": self._show_price_results,
            "calendar_done": self._on_calendar_done,
            "notice": self._on_notice,
            "briefing": self._on_briefing,
            "setup_needed": self._on_setup_needed,
        }.get(kind)
        if handler is not None:
            handler(*values)

    # ----- closing ----------------------------------------------------------------

    def destroy(self) -> None:
        # Cancel animation/polling timers so none fires into a destroyed interpreter.
        # Plain Tcl "after cancel": after_cancel() also deletes the callback's Tcl command, and for
        # timers a child widget scheduled (chat box, bubble) that command belongs to the child, whose
        # own destroy then fails with "can't delete Tcl command" and the app never closes.
        for after_id in self.tk.splitlist(self.tk.call("after", "info")):
            self.tk.call("after", "cancel", after_id)
        super().destroy()

    def quit_app(self) -> None:
        self._stop_games()
        self._update_settings(x=self.winfo_x(), y=self.winfo_y())
        self.destroy()


def selfcheck() -> None:
    """Build check: the character window comes up with its art, in a temp folder. Raises if not."""
    with tempfile.TemporaryDirectory() as tmp:
        app = MascotApp(Path(tmp), with_windows=True)
        try:
            app.update()
            if not app.art.image_path("neutral", app.persona.id, full=False):
                raise RuntimeError(f"캐릭터 그림을 찾지 못했습니다: {ASSETS_DIR}")
            if app._actor is None:
                raise RuntimeError("움직이는 그림을 불러오지 못했습니다 (Pillow 또는 puppet 폴더)")
        finally:
            app.destroy()


def run_mascot(with_windows: bool = False) -> None:
    MascotApp(with_windows=with_windows).mainloop()
