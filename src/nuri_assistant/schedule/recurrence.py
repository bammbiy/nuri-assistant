"""Repeating calendar events: expands an iCalendar RRULE into start times.

Pure functions on naive wall-clock datetimes. Only the parts of RFC 5545 that calendar apps
commonly write are supported; an event with any other rule keeps just its first occurrence.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from collections.abc import Iterator

MAX_ITERATIONS = 40000  # a daily event keeps working for about a century after its first day

_WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_BYDAY_RE = re.compile(r"^([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)$")
_SUPPORTED_KEYS = {"FREQ", "INTERVAL", "COUNT", "UNTIL", "BYDAY", "BYMONTHDAY", "WKST"}
# Which BYxxx parts each frequency can be combined with.
_ALLOWED_FILTERS = {"DAILY": set(), "WEEKLY": {"BYDAY"}, "MONTHLY": {"BYDAY", "BYMONTHDAY"}, "YEARLY": set()}

Weekday = tuple[int | None, int]  # (2, 0) = second Monday, (-1, 4) = last Friday, (None, 0) = every Monday


@dataclass(frozen=True)
class _Pattern:
    """A rule that passed validation."""

    freq: str
    interval: int
    byday: list[Weekday] | None
    bymonthday: list[int] | None


def split_rule(rrule: str) -> dict[str, str] | None:
    """``FREQ=DAILY;COUNT=3`` -> ``{"FREQ": "DAILY", "COUNT": "3"}``, or None if it is not key=value pairs."""

    parts: dict[str, str] = {}
    for item in rrule.split(";"):
        if not item.strip():
            continue
        key, sep, value = item.partition("=")
        if not sep:
            return None
        parts[key.strip().upper()] = value.strip()
    return parts


def occurrences(start: datetime, rule: dict[str, str] | None) -> Iterator[datetime]:
    """Yield start times in increasing order, ``start`` first. COUNT and UNTIL are left to the caller."""

    yield start
    pattern = _read_pattern(rule) if rule else None
    if pattern is None:
        return
    repeat = {"DAILY": _daily, "WEEKLY": _weekly, "MONTHLY": _monthly, "YEARLY": _yearly}[pattern.freq]
    try:
        yield from repeat(start, pattern)
    except (OverflowError, ValueError):  # ran past year 9999
        return


def _read_pattern(rule: dict[str, str]) -> _Pattern | None:
    freq = rule.get("FREQ", "").upper()
    filters = rule.keys() & {"BYDAY", "BYMONTHDAY"}
    if rule.keys() - _SUPPORTED_KEYS or freq not in _ALLOWED_FILTERS or filters - _ALLOWED_FILTERS[freq]:
        return None
    try:
        interval = int(rule.get("INTERVAL", "1"))
        byday = _parse_byday(rule["BYDAY"]) if "BYDAY" in rule else None
        bymonthday = _parse_bymonthday(rule["BYMONTHDAY"]) if "BYMONTHDAY" in rule else None
    except ValueError:
        return None
    if interval < 1:
        return None
    if freq == "WEEKLY" and any(ordinal is not None for ordinal, _ in byday or ()):
        return None  # "every second Monday of the week" means nothing
    return _Pattern(freq, interval, byday, bymonthday)


def _parse_byday(value: str) -> list[Weekday]:
    days: list[Weekday] = []
    for item in value.upper().split(","):
        match = _BYDAY_RE.match(item.strip())
        if not match:
            raise ValueError(f"bad BYDAY: {item!r}")
        ordinal = int(match.group(1)) if match.group(1) else None
        if ordinal is not None and not 1 <= abs(ordinal) <= 5:
            raise ValueError(f"bad BYDAY: {item!r}")
        days.append((ordinal, _WEEKDAYS[match.group(2)]))
    return days


def _parse_bymonthday(value: str) -> list[int]:
    days = [int(item) for item in value.split(",")]
    if any(not 1 <= abs(day) <= 31 for day in days):
        raise ValueError(f"bad BYMONTHDAY: {value!r}")
    return days


def _daily(start: datetime, pattern: _Pattern) -> Iterator[datetime]:
    for step in range(1, MAX_ITERATIONS):
        yield start + timedelta(days=step * pattern.interval)


def _weekly(start: datetime, pattern: _Pattern) -> Iterator[datetime]:
    weekdays = sorted({weekday for _, weekday in pattern.byday}) if pattern.byday else [start.weekday()]
    monday = start - timedelta(days=start.weekday())
    for step in range(MAX_ITERATIONS):
        week = monday + timedelta(weeks=step * pattern.interval)
        for weekday in weekdays:
            moment = week + timedelta(days=weekday)
            if moment > start:
                yield moment


def _monthly(start: datetime, pattern: _Pattern) -> Iterator[datetime]:
    for step in range(MAX_ITERATIONS):
        years, month0 = divmod(start.month - 1 + step * pattern.interval, 12)
        year, month = start.year + years, month0 + 1
        for day in _month_days(year, month, pattern, start.day):
            moment = start.replace(year=year, month=month, day=day)
            if moment > start:
                yield moment


def _yearly(start: datetime, pattern: _Pattern) -> Iterator[datetime]:
    for year in range(start.year + pattern.interval, 10000, pattern.interval):
        if (start.month, start.day) != (2, 29) or calendar.isleap(year):
            yield start.replace(year=year)


def _month_days(year: int, month: int, pattern: _Pattern, default_day: int) -> list[int]:
    """Days of one month the pattern picks. BYDAY and BYMONTHDAY together keep only the days in both."""

    first_weekday, length = calendar.monthrange(year, month)
    if pattern.byday is None and pattern.bymonthday is None:
        return [default_day] if default_day <= length else []
    picked = set(range(1, length + 1))
    if pattern.bymonthday is not None:
        picked &= {day if day > 0 else length + 1 + day for day in pattern.bymonthday}
    if pattern.byday is not None:
        matching: set[int] = set()
        for ordinal, weekday in pattern.byday:
            days = list(range(1 + (weekday - first_weekday) % 7, length + 1, 7))
            if ordinal is None:
                matching.update(days)
            elif abs(ordinal) <= len(days):
                matching.add(days[ordinal - 1 if ordinal > 0 else ordinal])
        picked &= matching
    return sorted(picked)
