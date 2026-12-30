from __future__ import annotations

import random
import unittest
from datetime import datetime, timedelta

from src.nuri_assistant.announcements import (
    compose_briefing,
    clipboard_line,
    chime_line,
    compose_wrapup,
    day_line,
    game_line,
    downloads_line,
    holiday_line,
    level_up_line,
    nag_line,
    occasion_line,
    presence_line,
    price_alert_line,
    price_text,
    reminder_line,
    spoken_hour,
    timer_line,
    until_text,
    with_weather,
)
from src.nuri_assistant.companion import PERSONAS, get_persona
from src.nuri_assistant.companion import parse_confirmation
from src.nuri_assistant.focus import FocusTimer
from src.nuri_assistant.fun.seasons import Holiday
from src.nuri_assistant.pricewatch.checker import CheckResult
from src.nuri_assistant.pricewatch.sources import Offer
from src.nuri_assistant.pricewatch.store import Watch
from src.nuri_assistant.schedule.store import Event
from src.nuri_assistant.todo.store import Todo

NOW = datetime(2026, 10, 6, 14, 30)
PERSONA = get_persona("nuri")


def event(title: str, start: datetime, all_day: bool = False) -> Event:
    return Event(1, title, start, all_day, None, False)


class UntilTextTest(unittest.TestCase):
    def test_wording(self) -> None:
        cases = [
            (event("x", NOW, all_day=True), "오늘"),
            (event("x", NOW - timedelta(minutes=5)), "지금"),
            (event("x", NOW + timedelta(minutes=10)), "10분 뒤에"),
            (event("x", NOW + timedelta(hours=1)), "1시간 뒤에"),
            (event("x", NOW + timedelta(minutes=65)), "1시간 5분 뒤에"),
        ]
        for item, expected in cases:
            self.assertEqual(until_text(item, NOW), expected)

    def test_reminder_uses_persona_template(self) -> None:
        line = reminder_line(PERSONA, event("치과", NOW + timedelta(minutes=10)), NOW)
        self.assertEqual(line, PERSONA.reminder.format(when="10분 뒤에", title="치과"))


class NagAndTimerTest(unittest.TestCase):
    def test_nag_kinds(self) -> None:
        todo = Todo(1, "보고서", datetime(2026, 10, 7), True, False)
        self.assertEqual(nag_line(PERSONA, todo, "eve"), (PERSONA.todo_nag.format(title="보고서", when="내일까지"), "thinking"))
        self.assertEqual(nag_line(PERSONA, todo, "day"), (PERSONA.todo_nag.format(title="보고서", when="오늘까지"), "angry"))

    def test_timer_lines(self) -> None:
        timer = FocusTimer()
        timer.start(NOW, 50, 10)
        self.assertEqual(timer_line(PERSONA, timer, "focus_done"), (PERSONA.focus_done.format(minutes=10), "happy"))
        self.assertEqual(timer_line(PERSONA, timer, "break_done"), (PERSONA.break_done.format(minutes=50), "neutral"))
        self.assertEqual(timer_line(PERSONA, timer, "all_done"), (PERSONA.all_done, "happy"))

    def test_price_alert(self) -> None:
        watch = Watch(1, "에어팟", "", None, None, None, "", "", None, None, "")
        result = CheckResult(watch, Offer("에어팟 프로", 299000, "쿠팡", "https://example.com"), True, "new_low")
        self.assertEqual(price_alert_line(PERSONA, result), PERSONA.price_alert.format(title=watch.label, price="299,000원", mall="쿠팡"))


class WindowLineTest(unittest.TestCase):
    def test_day_line_counts_or_gives_the_day_off(self) -> None:
        for persona in PERSONAS.values():
            self.assertIn("2", day_line(persona, 2))
            self.assertNotIn("{", day_line(persona, 2))
            self.assertNotIn("0", day_line(persona, 0))

    def test_price_text_without_a_mall_has_no_empty_brackets(self) -> None:
        for persona in PERSONAS.values():
            self.assertNotIn("(", price_text(persona, "이어폰", 41900, "").replace("이(가)", ""))
            self.assertIn("(쿠팡)", price_text(persona, "이어폰", 41900, "쿠팡"))


class BriefingTest(unittest.TestCase):
    def test_nothing_to_say(self) -> None:
        self.assertIsNone(compose_briefing(PERSONA, [], [], NOW.date()))

    def test_events_are_capped_at_four(self) -> None:
        events = [event(f"일정{i}", NOW.replace(hour=9 + i)) for i in range(5)] + [event("휴가", NOW, all_day=True)]
        text, headline = compose_briefing(PERSONA, events, [], NOW.date())
        self.assertEqual(headline, PERSONA.briefing.format(count=6))
        lines = text.split("\n")
        self.assertEqual(lines[1:], ["· 09:30 일정0", "· 10:30 일정1", "· 11:30 일정2", "· 12:30 일정3", "· 외 2개"])

    def test_todos_only(self) -> None:
        todos = [Todo(i, f"할일{i}", datetime(2026, 10, 6), True, False) for i in range(4)]
        text, headline = compose_briefing(PERSONA, [], todos, NOW.date())
        self.assertEqual(headline, "오늘 챙겨야 할 일이 있어요.")
        self.assertEqual(text, "오늘 챙겨야 할 일이 있어요.\n할 일: 할일0(오늘), 할일1(오늘), 할일2(오늘) 외 1개")


class PresenceTest(unittest.TestCase):
    def test_lines(self) -> None:
        self.assertEqual(presence_line(PERSONA, "welcome_back", 80),
                         (PERSONA.welcome_back.format(minutes="1시간 20분"), "happy"))
        self.assertEqual(presence_line(PERSONA, "break", 60), (PERSONA.take_break.format(minutes="1시간"), "thinking"))
        self.assertEqual(presence_line(PERSONA, "water", 0), (PERSONA.drink_water, "neutral"))

    def test_every_persona_has_lines(self) -> None:
        for persona in PERSONAS.values():
            self.assertTrue(persona.wrapup.strip(), persona.id)
            self.assertTrue(persona.drink_water.strip(), persona.id)
            self.assertIn("{minutes}", persona.welcome_back, persona.id)
            self.assertIn("{minutes}", persona.take_break, persona.id)

    def test_with_weather(self) -> None:
        self.assertEqual(with_weather(("a", "b"), None), ("a", "b"))
        self.assertIsNone(with_weather(None, None))
        self.assertEqual(with_weather(None, "맑음"), ("맑음", "맑음"))
        self.assertEqual(with_weather(("본문", "헤드"), "맑음"), ("본문\n맑음", "헤드 맑음"))


class GameLineTest(unittest.TestCase):
    def test_lines(self) -> None:
        for persona in PERSONAS.values():
            first, again = game_line(persona, "start", "도타 2", 10)[0], game_line(persona, "start", "도타 2", 90)[0]
            self.assertNotIn("1시간", first)
            self.assertIn("1시간 30분", again)
            for line in (first, again, *(game_line(persona, kind, "도타 2", 120)[0] for kind in ("long", "end"))):
                self.assertIn("도타 2", line, persona.id)
                self.assertNotIn("{", line, persona.id)
            self.assertIn("2시간", game_line(persona, "long", "도타 2", 120)[0])
            for kind in ("start", "end"):
                line = game_line(persona, kind, "도타 2", 120, "와드 놓기")[0]
                self.assertTrue(line.startswith(game_line(persona, kind, "도타 2", 120)[0] + "\n"))
                self.assertIn("와드 놓기", line, persona.id)
                self.assertNotIn("{", line, persona.id)

    def test_wrapup_games(self) -> None:
        text, _ = compose_wrapup(PERSONA, (0, 0), [], [], [("롤", 60), ("도타 2", 20), ("원신", 5)])
        self.assertIn("· 게임 1시간 25분: 롤, 도타 2 외 1개", text)


class WrapupTest(unittest.TestCase):
    def todos(self, count: int) -> list[Todo]:
        return [Todo(i, f"일{i}", None, True, True) for i in range(count)]

    def test_full(self) -> None:
        tomorrow = [event("회의", datetime(2026, 10, 7, 9, 5)), event("저녁", datetime(2026, 10, 7, 19, 0))]
        text, headline = compose_wrapup(PERSONA, (2, 80), self.todos(5), tomorrow)
        self.assertEqual(headline, PERSONA.wrapup)
        self.assertEqual(text.split("\n"), [
            PERSONA.wrapup,
            "· 집중 2번, 1시간 20분",
            "· 끝낸 일 5개: 일0, 일1, 일2 외 2개",
            "· 내일 첫 일정: 09:05 회의 (총 2개)",
        ])

    def test_three_done_has_no_more_and_single_all_day_event(self) -> None:
        tomorrow = [event("휴가", datetime(2026, 10, 7), all_day=True)]
        text, _ = compose_wrapup(PERSONA, (0, 0), self.todos(3), tomorrow)
        lines = text.split("\n")
        self.assertEqual(lines[1:], ["· 끝낸 일 3개: 일0, 일1, 일2", "· 내일 첫 일정: 하루 종일 휴가"])

    def test_nothing(self) -> None:
        text, _ = compose_wrapup(PERSONA, (0, 0), [], [])
        self.assertEqual(text.split("\n")[1:], ["· 오늘은 기록된 집중이나 끝낸 일이 없어요.", "· 내일은 일정이 없어요."])


class SpecialLinesTest(unittest.TestCase):
    def test_level_up_line_levels_and_clamping(self) -> None:
        lines = PERSONA.level_up
        for level in (1, 2, 3):
            self.assertEqual(level_up_line(PERSONA, level), (lines[level - 1], "shy"))
        self.assertEqual(level_up_line(PERSONA, 0)[0], lines[0])
        self.assertEqual(level_up_line(PERSONA, 9)[0], lines[-1])

    def test_occasion_line(self) -> None:
        self.assertEqual(occasion_line(PERSONA, "birthday", 0), (PERSONA.birthday, "happy"))
        text, expression = occasion_line(PERSONA, "together", 100)
        self.assertEqual((text, expression), (PERSONA.together.format(days=100), "happy"))
        self.assertIn("100", text)

    def test_downloads_line(self) -> None:
        self.assertIn("12개", downloads_line(12, True))
        self.assertIn("정리해 둘까요", downloads_line(12, True))
        self.assertIn("매체코드", downloads_line(12, False))
        self.assertNotEqual(downloads_line(12, True), downloads_line(12, False))

    def test_clipboard_line(self) -> None:
        self.assertIn("가격", clipboard_line("price", "", ""))
        text = clipboard_line("event", "치과", "내일 15:00")
        self.assertIn("치과", text)
        self.assertIn("내일 15:00", text)


class ConfirmationTest(unittest.TestCase):
    def test_yes_no_and_chat(self) -> None:
        self.assertIs(parse_confirmation("응!"), True)
        self.assertIs(parse_confirmation(" OK. "), True)
        self.assertIs(parse_confirmation("아니요~"), False)
        self.assertIsNone(parse_confirmation("응 근데 시간 바꿔 줘"))


class ChimeHolidayTest(unittest.TestCase):
    def test_spoken_hour(self) -> None:
        cases = {0: "새벽 12시", 5: "새벽 5시", 6: "오전 6시", 11: "오전 11시", 12: "낮 12시", 13: "오후 1시",
                 17: "오후 5시", 18: "저녁 6시", 20: "저녁 8시", 21: "밤 9시", 23: "밤 11시"}
        for hour, text in cases.items():
            self.assertEqual(spoken_hour(hour), text, hour)

    def test_chime_line(self) -> None:
        now = datetime(2026, 10, 6, 15, 0)
        text, expression = chime_line(get_persona("nuri"), now, random.Random(1))
        self.assertIn("오후 3시", text)
        self.assertEqual(expression, "neutral")
        for persona in PERSONAS.values():
            for seed in range(5):
                text, _ = chime_line(persona, now, random.Random(seed))
                self.assertNotIn("{", text)
                self.assertIn("오후 3시", text)

    def test_holiday_line(self) -> None:
        for persona in PERSONAS.values():
            for holiday in (Holiday("holiday", "크리스마스"), Holiday("season", "봄")):
                text, expression = holiday_line(persona, holiday)
                self.assertNotIn("{", text)
                self.assertIn(holiday.name, text)
                self.assertEqual(expression, "happy")


if __name__ == "__main__":
    unittest.main()
