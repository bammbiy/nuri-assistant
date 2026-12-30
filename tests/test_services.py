from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from src.nuri_assistant.companion import CompanionSettings
from src.nuri_assistant.schedule.ical import CalendarEvent
from src.nuri_assistant.services import Services, rename_options


class ServicesTest(unittest.TestCase):
    def test_wiring_without_tk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = CompanionSettings()
            services = Services(Path(tmp), lambda: settings)

            names = {spec["function"]["name"] for spec in services.toolbox.specs}
            self.assertTrue({"add_event", "add_todo", "add_price_watch", "start_focus_timer", "search_game_tips"} <= names)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["companion.sqlite3", "history.sqlite3"])

            # Price sources follow the settings as they change at runtime.
            self.assertEqual(services.price_sources(), [])
            settings = replace(settings, naver_client_id="id", naver_client_secret="secret")
            self.assertEqual(len(services.price_sources()), 1)

    def test_clear_lists_keeps_what_she_remembers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            services = Services(Path(tmp), CompanionSettings)
            now = datetime(2026, 12, 30, 9, 0)
            services.schedule.add("치과", now, False, None)
            services.schedule.sync_imported("ical", [CalendarEvent("u1", "회사 회의", now, False)], now)
            services.todos.add("장보기")
            services.todos.set_done(services.todos.add("빨래").id)
            watch = services.watches.add("이어폰", "", 1000)
            services.watches.record(watch.id, 900, "네이버", "", now, False)
            services.focus_log.add(now, 25)
            services.games.add_custom("내 게임", "mygame.exe")
            services.games.add_time("내 게임", now.date(), 600)
            services.store.add("nuri", "user", "안녕")
            services.memos.add("고양이 이름은 나비")
            services.affection.add("nuri", "chat", now)
            closeness = services.affection.level("nuri")

            services.clear_lists()

            day = (now - timedelta(days=1), now + timedelta(days=1))
            self.assertEqual([event.title for event in services.schedule.between(*day)], ["회사 회의"])
            self.assertEqual((services.todos.open(), services.todos.recently_done()), ([], []))
            self.assertEqual((services.watches.all(), services.watches.history(watch.id)), ([], []))
            self.assertEqual(services.focus_log.summary(*day), (0, 0))
            self.assertEqual(services.games.records(now.date()), [])
            self.assertEqual([line["content"] for line in services.store.recent("nuri")], ["안녕"])
            self.assertEqual([memo.text for memo in services.memos.all()], ["고양이 이름은 나비"])
            self.assertEqual(services.affection.level("nuri"), closeness)

    def test_rename_options_extensions(self) -> None:
        from src.nuri_assistant.classic.tools import RenameOptions

        def exts(value):
            return rename_options(replace(CompanionSettings(), rename_extensions=value)).extensions

        self.assertEqual(exts(["pdf", ".HWP", "pdf"]), (".pdf", ".hwp"))
        self.assertEqual(exts("jpg, png"), (".jpg", ".png"))
        self.assertEqual(exts([]), RenameOptions.extensions)


if __name__ == "__main__":
    unittest.main()
