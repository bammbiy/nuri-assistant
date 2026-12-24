from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from src.nuri_assistant.games import Game, GameStore, GameTracker, clean_exe, find_games, running_programs, window_programs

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
