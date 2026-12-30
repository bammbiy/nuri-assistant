"""The character app's stores, background helpers and model tools, wired together without Tk.

MascotApp owns one Services; keeping the wiring here lets it be built (and tested) headless.
"""

from __future__ import annotations

from pathlib import Path
from collections.abc import Callable

from .classic.storage import HistoryStore
from .classic.tools import FileTools, RenameOptions
from .companion import CompanionSettings, ConversationStore, ToolBox
from .companion.affection import AffectionStore
from .db import connect
from .focus import FocusLog, FocusTimer, FocusTools
from .fun import FunTools
from .games import GameStore, GameTools, GameTracker
from .memo import MemoStore, MemoTools
from .paths import HISTORY_DB, MEMORY_DB
from .pricewatch import NaverShopping, PriceChecker, PriceTools, WatchStore
from .schedule import ScheduleStore, ScheduleTools
from .todo import TodoStore, TodoTools


# What "처음 상태로 되돌리기" empties. Events read from a connected calendar stay: they are not ours, and the
# next sync would bring them back. Conversations, memos and closeness are never in this list.
LISTS = ("schedule_events WHERE source = ''", "todos", "price_history", "price_watches", "focus_sessions", "game_days", "games")


def _clean_extensions(raw) -> tuple[str, ...]:
    """companion.json may be hand-edited: accept a list or a comma/space separated string."""

    if isinstance(raw, str):
        raw = raw.replace(",", " ").split()
    elif not isinstance(raw, (list, tuple)):
        raw = ()
    found: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        name = item.strip().lstrip(".").strip().lower()
        if name and "." + name not in found:
            found.append("." + name)
    return tuple(found)


def rename_options(settings: CompanionSettings) -> RenameOptions:
    return RenameOptions(settings.rename_rule, settings.rename_media,
                         _clean_extensions(settings.rename_extensions) or RenameOptions.extensions,
                         settings.rename_skip_named)


def price_sources(settings: CompanionSettings) -> list:
    """Search APIs the user has keys for (only Naver Shopping today)."""

    sources = []
    if settings.naver_client_id and settings.naver_client_secret:
        sources.append(NaverShopping(settings.naver_client_id, settings.naver_client_secret))
    return sources


class Services:
    def __init__(self, app_dir: Path, settings: Callable[[], CompanionSettings]) -> None:
        # Settings change at runtime (API keys), so sources are looked up on every check.
        self.price_sources: Callable[[], list] = lambda: price_sources(settings())
        self.db_path = db = app_dir / MEMORY_DB.name
        self.store = ConversationStore(db)
        self.schedule = ScheduleStore(db)
        self.watches = WatchStore(db)
        self.price_checker = PriceChecker(self.watches, self.price_sources)
        self.todos = TodoStore(db)
        self.focus_timer = FocusTimer()
        self.focus_log = FocusLog(db)
        self.affection = AffectionStore(db)
        self.memos = MemoStore(db)
        self.games = GameStore(db)
        self.game_tracker = GameTracker()
        self.history = HistoryStore(app_dir / HISTORY_DB.name)
        self.toolbox = ToolBox([
            ScheduleTools(self.schedule),
            TodoTools(self.todos),
            PriceTools(self.watches, self.price_checker),
            FocusTools(self.focus_timer),
            FileTools(self.history, lambda: rename_options(settings())),
            MemoTools(self.memos),
            FunTools(lambda: settings().persona_id),
            GameTools(lambda: self.game_tracker.recent.name if self.game_tracker.recent else ""),
        ])

    def clear_lists(self) -> None:
        """Empty the user's lists and records, all of them or none; what the assistant remembers stays."""

        with connect(self.db_path) as conn:
            for table in LISTS:
                conn.execute(f"DELETE FROM {table}")
