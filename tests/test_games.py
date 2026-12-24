from __future__ import annotations

import random
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from src.nuri_assistant.games import (Game, GameStore, GameTools, GameTracker, TipPicker, clean_exe, find_games,
                                      running_programs, window_programs)
from src.nuri_assistant.games.catalog import CATALOG
from src.nuri_assistant.games.tips import TIPS, find_game, search_tips

LOL = Game("리그 오브 레전드", gap_minutes=8)
MAPLE = Game("메이플스토리")
START = datetime(2026, 12, 24, 20, 0)


class CatalogTest(unittest.TestCase):
    def test_find(self) -> None:
        programs = {1: "explorer.exe", 2: "league of legends.EXE", 3: "LeagueClient.exe", 4: "MyGame.exe"}
        self.assertEqual(find_games(programs, [("내 게임", "mygame.exe")]), {2: LOL, 4: Game("내 게임")})

    def test_clean_exe(self) -> None:
        for typed, name in ((r'"C:\Games\Foo.exe"', "Foo.exe"), ("foo", "foo.exe"), (" a.EXE ", "a.EXE"), (" ", "")):
            self.assertEqual(clean_exe(typed), name)


class TrackerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tracker, self.now = GameTracker(), START
        self.look({})

    def look(self, games, front=None, seconds=10, nag=0):
        self.now += timedelta(seconds=seconds)
        return self.tracker.update(self.now, games, front, nag)

    def play(self, games, front, minutes, nag=0):
        return [event for _ in range(minutes * 6) for event in self.look(games, front, nag=nag)]

    def test_session(self) -> None:
        self.assertEqual(self.look({1: MAPLE}), [("start", MAPLE, 0)])  # just launched, no window yet
        events = self.play({1: MAPLE}, 1, 30)
        self.assertEqual({kind for kind, _, _ in events}, {"played"})
        events += self.play({}, None, 2)
        self.assertEqual(events[-1], ("end", MAPLE, 30))
        self.assertEqual(sum(value for kind, _, value in events if kind == "played"), 30 * 60)
        self.assertEqual(self.play({}, None, 5), [])

    def test_matches_are_one_session_without_the_gap(self) -> None:
        self.look({1: LOL}, 1)
        self.play({1: LOL}, 1, 30)
        self.assertEqual(self.play({}, None, 7), [])
        events = self.play({2: LOL}, 2, 30) + self.play({}, None, 9)
        self.assertEqual([event for event in events if event[0] != "played"], [("end", LOL, 59)])

    def test_left_in_the_background(self) -> None:
        tracker = GameTracker()  # already running when the app starts, never in front
        self.assertEqual(tracker.update(START, {1: MAPLE}, 9), [])
        self.assertEqual(tracker.update(START + timedelta(seconds=10), {1: MAPLE}, 9), [])
        self.look({1: MAPLE}, 1)
        events = self.play({1: MAPLE}, 9, 30)
        self.assertEqual(events[-1], ("end", MAPLE, 10))

    def test_nag_repeats(self) -> None:
        self.look({1: MAPLE}, 1)
        events = self.play({1: MAPLE}, 1, 125, nag=60)
        self.assertEqual([event for event in events if event[0] == "long"], [("long", MAPLE, 60), ("long", MAPLE, 120)])

    def test_switching_games(self) -> None:
        self.look({1: MAPLE}, 1)
        self.play({1: MAPLE}, 1, 5)
        events = self.look({1: MAPLE, 2: LOL}, 2)
        self.assertEqual([event for event in events if event[0] != "played"], [("end", MAPLE, 5), ("start", LOL, 0)])
        self.play({}, None, 9)
        self.assertEqual((self.tracker.game, self.tracker.recent), (None, LOL))

    def test_sleep_is_not_played(self) -> None:
        self.look({1: MAPLE}, 1)
        self.play({1: MAPLE}, 1, 5)
        events = self.look({1: MAPLE}, 1, seconds=8 * 3600)
        self.assertIn(("end", MAPLE, 5), events)
        self.assertEqual(self.tracker.minutes, 0)

    def test_stop_hands_over_unsaved_time(self) -> None:
        self.look({1: MAPLE}, 1)
        for _ in range(3):
            self.look({1: MAPLE}, 1)
        self.assertEqual(self.tracker.stop(), [("played", MAPLE, 30)])
        self.assertEqual(self.tracker.stop(), [])


class StoreTest(unittest.TestCase):
    def test_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store, today = GameStore(Path(tmp) / "a.sqlite3"), date(2026, 12, 24)
            store.add_time("발로란트", today, 1800)
            store.add_time("발로란트", today, 1800)
            store.add_time("발로란트", today - timedelta(days=6), 600)
            store.add_time("발로란트", today - timedelta(days=7), 600)
            store.add_time("도타 2", today, 59)
            self.assertEqual(store.played_on(today), [("발로란트", 60)])
            self.assertEqual(store.minutes("도타 2", today), 0)
            store.add_custom("내 게임", r"C:\g\my.exe")
            store.add_custom("내 게임", "my2")
            self.assertEqual(store.custom(), [("내 게임", "my2.exe")])
            for name, program in (("", "a.exe"), ("a", " "), ("다른 이름", "MY2.exe")):
                with self.assertRaises(ValueError):
                    store.add_custom(name, program)
            first, *rest = store.records(today)
            self.assertEqual((first.name, first.today, first.week, first.total), ("발로란트", 60, 70, 80))
            for record in (first, *rest):
                store.delete(record.id)
            self.assertEqual((store.records(today), store.custom(), store.played_on(today)), ([], [], []))


class TipsTest(unittest.TestCase):
    def test_every_catalog_game_has_tips(self) -> None:
        self.assertEqual(set(TIPS), {game.name for game in CATALOG.values()})
        for name, tips in TIPS.items():
            self.assertGreaterEqual(min(len(tips.start), len(tips.end)), 2, name)
            for tip in tips.start + tips.end:
                self.assertTrue(tip.text.endswith("기"), tip.text)  # fits every character's "{tip}."
                self.assertIn(tip.text, search_tips(name, tip.keywords)[0])

    def test_names(self) -> None:
        for typed, name in (("롤", "리그 오브 레전드"), ("LoL", "리그 오브 레전드"), ("스타크래프트2", "스타크래프트 2"),
                            ("스타크래프트 리마스터", "스타크래프트"), ("디아블로 4", "디아블로 4"), ("디아블로 3", None),
                            ("패스 오브 엑자일 2", None), ("롤토체스", None), ("모르는 게임", None), ("", None)):
            self.assertEqual(find_game(typed), name, typed)

    def test_search(self) -> None:
        tips, missing = search_tips("리그 오브 레전드", "롤 와드는 언제 박아?")
        self.assertIn("와드", tips[0])
        self.assertNotIn("와드는", missing)
        self.assertEqual(search_tips("리그 오브 레전드", "요네")[0], [])
        tips, missing = search_tips("리그 오브 레전드", "요네 라인전")
        self.assertTrue(tips)
        self.assertEqual(missing, ["요네"])
        self.assertEqual(len(search_tips("도타 2", "꿀팁 알려줘")[0]), 3)

    def test_tool(self) -> None:
        current = ""
        tools = GameTools(lambda: current)

        def ask(**arguments):
            return tools.execute("search_game_tips", arguments)

        self.assertIn("물어보세요", ask(topic="와드")["error"])
        self.assertEqual(ask(topic="롤 와드")["game"], "리그 오브 레전드")
        current = "도타 2"
        self.assertEqual(ask(game=None, topic="와드")["game"], "도타 2")
        self.assertEqual(ask(game="지금 하는 게임")["game"], "도타 2")
        self.assertFalse(ask(game="테트리스")["ok"])  # not the current game's tips
        self.assertFalse(ask(game="롤", topic="요네")["ok"])
        self.assertIn("요네", ask(game="롤", topic="요네 라인전")["unknown"])
        current = "내가 추가한 게임"
        self.assertFalse(ask()["ok"])

    def test_picker_uses_all_before_repeating(self) -> None:
        picker = TipPicker(random.Random(1))
        tips = {tip.text for tip in TIPS["도타 2"].start}
        self.assertEqual({picker.pick("도타 2", "start") for _ in tips}, tips)
        self.assertIn(picker.pick("도타 2", "start"), tips)
        self.assertEqual(picker.pick("내 게임", "end"), "")


class ProcessesTest(unittest.TestCase):
    def test_running_programs(self) -> None:
        programs = running_programs()
        if sys.platform == "win32":
            self.assertIn(Path(sys.executable).name.lower(), {name.lower() for name in programs.values()})
            self.assertIsInstance(window_programs(), list)
        else:
            self.assertIsNone(programs)
            self.assertEqual(window_programs(), [])


if __name__ == "__main__":
    unittest.main()
