"""Minimal iCalendar (.ics) reader built on the standard library only.

Pure functions: no file or network access. ``parse_ics`` returns the event
occurrences that start inside a window, expressed as naive local wall-clock
datetimes. Anything that cannot be understood is skipped instead of raising.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
from itertools import islice
from collections.abc import Iterator
from zoneinfo import ZoneInfo

from .recurrence import MAX_ITERATIONS, occurrences, split_rule

EMPTY_TITLE = "(제목 없음)"
MAX_TITLE = 120
HORIZON_SLACK = timedelta(days=2)  # zone offsets can move an occurrence across the window's edge


@dataclass(frozen=True)
class CalendarEvent:
    uid: str
    title: str
    start: datetime  # naive, local wall-clock time
    all_day: bool


@dataclass
class _Raw:
    uid: str
    title: str
    wall: datetime
    zone: tzinfo | None
    all_day: bool
    cancelled: bool
    rrule: str | None
    exdates: list[tuple[str, dict[str, str]]]
    recurrence_id: tuple[str, dict[str, str]] | None


def _unfold(text: str) -> list[str]:
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    out: list[str] = []
    for line in text.split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def _split_line(line: str) -> tuple[str, dict[str, str], str] | None:
    """Split ``NAME;P=V:value`` into (NAME, params, value); quotes are respected."""
    n = len(line)
    i = 0
    while i < n and line[i] not in ";:":
        i += 1
    if i >= n:
        return None
    name = line[:i].strip().upper()
    params: dict[str, str] = {}
    while i < n and line[i] == ";":
        i += 1
        j = i
        while j < n and line[j] not in "=;:":
            j += 1
        pname = line[i:j].strip().upper()
        pval = ""
        if j < n and line[j] == "=":
            j += 1
            vstart = j
            quoted = False
            while j < n:
                c = line[j]
                if c == '"':
                    quoted = not quoted
                elif not quoted and c in ";:":
                    break
                j += 1
            pval = line[vstart:j].strip().strip('"')
        params[pname] = pval
        i = j
    if i >= n or line[i] != ":":
        return None
    return name, params, line[i + 1:]


def _unescape(value: str) -> str:
    def repl(m: re.Match) -> str:
        c = m.group(1)
        return " " if c in "nN" else c
    return re.sub(r"\\(.)", repl, value)


def _make_title(value: str) -> str:
    title = _unescape(value).strip()[:MAX_TITLE].strip()
    return title or EMPTY_TITLE


def _find_zone(tzid: str) -> tzinfo | None:
    if not tzid:
        return None
    try:
        return ZoneInfo(tzid)
    except (KeyError, ValueError, OSError):  # unknown name, or Windows without tz data
        return None


def _parse_value(value: str, params: dict[str, str]) -> tuple[datetime, tzinfo | None, bool, bool]:
    """Return (wall, zone, all_day, has_explicit_zone). Raises ValueError if bad."""
    v = value.strip()
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", v):
        return datetime.strptime(v, "%Y%m%d"), None, True, False
    if v.endswith(("Z", "z")):
        return _parse_datetime(v[:-1]), timezone.utc, False, True
    wall = _parse_datetime(v)
    tzid = params.get("TZID", "")
    zone = _find_zone(tzid)
    return wall, zone, False, zone is not None


def _parse_datetime(v: str) -> datetime:
    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M"):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            pass
    raise ValueError(f"bad datetime: {v!r}")


def _to_local(wall: datetime, zone: tzinfo | None, tz: tzinfo | None) -> datetime:
    if zone is None:
        return wall
    return wall.replace(tzinfo=zone).astimezone(tz).replace(tzinfo=None)


class _Skip:
    """Set of local datetimes and whole dates to leave out."""

    def __init__(self) -> None:
        self.times: set[datetime] = set()
        self.days: set[date] = set()

    def add(self, value: str, params: dict[str, str], event_zone: tzinfo | None,
            tz: tzinfo | None) -> None:
        try:
            wall, zone, all_day, explicit = _parse_value(value, params)
        except ValueError:
            return
        if all_day:
            self.days.add(wall.date())
        else:
            self.times.add(_to_local(wall, zone if explicit else event_zone, tz))

    def __contains__(self, local: datetime) -> bool:
        return local in self.times or local.date() in self.days


def _collect_events(text: str) -> list[_Raw]:
    stack: list[str] = []
    current: list[tuple[str, dict[str, str], str]] | None = None
    raws: list[_Raw] = []
    for line in _unfold(text):
        parsed = _split_line(line)
        if parsed is None:
            continue
        name, params, value = parsed
        vname = value.strip().upper()
        if name == "BEGIN":
            if vname == "VEVENT" and stack and stack[-1] == "VEVENT":
                stack.pop()  # previous VEVENT was never closed
                current = None
            stack.append(vname)
            if vname == "VEVENT" and stack == ["VCALENDAR", "VEVENT"]:
                current = []
            continue
        if name == "END":
            if vname in stack:
                while stack:
                    popped = stack.pop()
                    if popped == "VEVENT" and current is not None:
                        raw = _build_raw(current)
                        if raw is not None:
                            raws.append(raw)
                        current = None
                    if popped == vname:
                        break
            continue
        if current is not None and stack and stack[-1] == "VEVENT":
            current.append((name, params, value))
    return raws


def _build_raw(props: list[tuple[str, dict[str, str], str]]) -> _Raw | None:
    first: dict[str, tuple[dict[str, str], str]] = {}
    exdates: list[tuple[str, dict[str, str]]] = []
    for name, params, value in props:
        if name == "EXDATE":
            for part in value.split(","):
                if part.strip():
                    exdates.append((part, params))
        elif name not in first:
            first[name] = (params, value)
    if "DTSTART" not in first:
        return None
    params, value = first["DTSTART"]
    try:
        wall, zone, all_day, _ = _parse_value(value, params)
    except ValueError:
        return None
    title = _make_title(first["SUMMARY"][1]) if "SUMMARY" in first else EMPTY_TITLE
    uid = first["UID"][1].strip() if "UID" in first else ""
    if not uid:
        uid = f"noid:{title}:{value.strip()}"
    status = first.get("STATUS", ({}, ""))[1].strip().upper()
    rid = None
    if "RECURRENCE-ID" in first:
        rid = (first["RECURRENCE-ID"][1], first["RECURRENCE-ID"][0])
    rrule = first["RRULE"][1] if "RRULE" in first else None
    return _Raw(uid, title, wall, zone, all_day, status == "CANCELLED", rrule, exdates, rid)


def parse_ics(text: str, window_start: datetime, window_end: datetime,
              tz: tzinfo | None = None) -> list[CalendarEvent]:
    """Return event occurrences with ``window_start <= start < window_end``.

    ``tz`` is the local time zone (None means the system's). Never raises on
    malformed input; unreadable events are skipped.
    """
    try:
        raws = _collect_events(text or "")
    except Exception:  # noqa: BLE001 - a broken file reads as an empty calendar
        return []

    # Occurrences that were moved or edited on their own: left out of the series they belong to.
    overrides: dict[str, _Skip] = {}
    for raw in raws:
        if raw.recurrence_id is not None:
            overrides.setdefault(raw.uid, _Skip()).add(*raw.recurrence_id, raw.zone, tz)

    found: dict[tuple[str, datetime], CalendarEvent] = {}
    for raw in raws:
        if raw.cancelled:
            continue
        try:
            for local in _starts(raw, overrides.get(raw.uid), window_end + HORIZON_SLACK, tz):
                if window_start <= local < window_end:
                    found.setdefault((raw.uid, local), CalendarEvent(raw.uid, raw.title, local, raw.all_day))
        except Exception:  # noqa: BLE001 - one unreadable event must not hide the others
            continue
    return sorted(found.values(), key=lambda e: (e.start, e.title, e.uid))


def _starts(raw: _Raw, override: _Skip | None, horizon: datetime, tz: tzinfo | None) -> Iterator[datetime]:
    """Local start times of one event, up to ``horizon`` (wall clock)."""
    if raw.recurrence_id is not None:
        yield _to_local(raw.wall, raw.zone, tz)
        return
    rule = split_rule(raw.rrule) if raw.rrule else None
    limit, allowed = MAX_ITERATIONS, None
    if rule:
        if "UNTIL" in rule:
            allowed = _make_until(rule["UNTIL"], tz)
        try:
            limit = min(limit, int(rule.get("COUNT", limit)))
        except ValueError:
            rule = None  # unreadable COUNT: the first occurrence only
    skipped = _Skip()
    for value, params in raw.exdates:
        skipped.add(value, params, raw.zone, tz)

    for wall in islice(occurrences(raw.wall, rule), max(limit, 0)):
        local = _to_local(wall, raw.zone, tz)
        if wall > horizon or (allowed is not None and not allowed(wall, local)):
            return
        if local not in skipped and (override is None or local not in override):
            yield local


def _make_until(until: str, tz: tzinfo | None):
    """Build a predicate (wall, local) -> bool telling whether an occurrence is allowed."""
    u = until.strip()
    try:
        if re.fullmatch(r"\d{8}", u):
            day = datetime.strptime(u, "%Y%m%d").date()
            return lambda wall, local: wall.date() <= day
        if u.endswith(("Z", "z")):
            limit = _to_local(_parse_datetime(u[:-1]), timezone.utc, tz)
            return lambda wall, local: local <= limit
        limit_wall = _parse_datetime(u)
        return lambda wall, local: wall <= limit_wall
    except ValueError:
        return lambda wall, local: True
