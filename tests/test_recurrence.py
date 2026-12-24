from __future__ import annotations

import unittest
from datetime import datetime
from itertools import islice

from src.nuri_assistant.schedule.recurrence import occurrences, split_rule


def days(start: datetime, rule: str, count: int) -> list[str]:
    return [moment.strftime("%Y-%m-%d") for moment in islice(occurrences(start, split_rule(rule)), count)]


class RecurrenceTest(unittest.TestCase):
    def test_weekly_on_several_days(self) -> None:
        # Starts on a Wednesday: that week's Monday is already past.
        self.assertEqual(days(datetime(2026, 1, 7, 9), "FREQ=WEEKLY;INTERVAL=2;BYDAY=FR,MO", 4),
                         ["2026-01-07", "2026-01-09", "2026-01-19", "2026-01-23"])

    def test_monthly_skips_short_months(self) -> None:
        self.assertEqual(days(datetime(2026, 1, 31), "FREQ=MONTHLY", 3), ["2026-01-31", "2026-03-31", "2026-05-31"])

    def test_monthly_by_position_and_from_the_end(self) -> None:
        self.assertEqual(days(datetime(2026, 1, 1), "FREQ=MONTHLY;BYDAY=2MO,-1FR", 4),
                         ["2026-01-01", "2026-01-12", "2026-01-30", "2026-02-09"])
        self.assertEqual(days(datetime(2026, 1, 1), "FREQ=MONTHLY;BYMONTHDAY=-1", 3),
                         ["2026-01-01", "2026-01-31", "2026-02-28"])

    def test_day_and_weekday_together_mean_both(self) -> None:
        self.assertEqual(days(datetime(2026, 1, 1), "FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13", 3),
                         ["2026-01-01", "2026-02-13", "2026-03-13"])

    def test_leap_day_comes_back_only_in_leap_years(self) -> None:
        self.assertEqual(days(datetime(2024, 2, 29), "FREQ=YEARLY", 3), ["2024-02-29", "2028-02-29", "2032-02-29"])

    def test_rules_that_are_not_understood_keep_the_first_one(self) -> None:
        for rule in ("FREQ=HOURLY", "FREQ=DAILY;INTERVAL=0", "FREQ=DAILY;BYSETPOS=1", "FREQ=WEEKLY;BYDAY=2MO",
                     "FREQ=YEARLY;BYMONTHDAY=3", "FREQ=MONTHLY;BYDAY=9MO", "FREQ=MONTHLY;BYMONTHDAY=0", "junk"):
            with self.subTest(rule):
                self.assertEqual(days(datetime(2026, 1, 1), rule, 5), ["2026-01-01"])

    def test_ends_quietly_at_the_last_year(self) -> None:
        for freq in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
            with self.subTest(freq):
                self.assertEqual(days(datetime(9999, 12, 31), f"FREQ={freq}", 5), ["9999-12-31"])


if __name__ == "__main__":
    unittest.main()
