"""Lines the app says on its own: reminders, nags, the morning briefing, timer and price alerts.

These are time-critical, so they are filled from the persona's templates and never go
through the model (CLAUDE.md principle 5). Kept free of Tk so they can be unit-tested.
"""

from __future__ import annotations

import random
from datetime import date, datetime
from collections.abc import Sequence
from typing import TYPE_CHECKING

from .manga import get_kit
from .pricewatch.checker import won
from .routine import duration_text

if TYPE_CHECKING:
    from .companion.personas import Persona
    from .focus.timer import FocusTimer
    from .fun.seasons import Holiday
    from .pricewatch.checker import CheckResult
    from .schedule.store import Event
    from .todo.store import Todo

BRIEFING_MAX_EVENTS = 4
BRIEFING_MAX_TODOS = 3
WRAPUP_MAX_DONE = 3
WRAPUP_MAX_GAMES = 2
GAME_AGAIN_MIN = 30  # played at least this long yesterday: "again?"


def until_text(event: Event, now: datetime) -> str:
    """'10분 뒤에', '1시간 뒤에', '지금', or '오늘' for all-day events."""

    if event.all_day:
        return "오늘"
    minutes = max(round((event.start - now).total_seconds() / 60), 0)
    if minutes == 0:
        return "지금"
    if minutes < 60:
        return f"{minutes}분 뒤에"
    hours, rest = divmod(minutes, 60)
    return f"{hours}시간 {rest}분 뒤에" if rest else f"{hours}시간 뒤에"


def reminder_line(persona: Persona, event: Event, now: datetime) -> str:
    return persona.reminder.format(when=until_text(event, now), title=event.title)


def nag_line(persona: Persona, todo: Todo, kind: str) -> tuple[str, str]:
    """(text, expression) for a todo nag; kind is "eve" (day before) or "day" (due today)."""

    when = "내일까지" if kind == "eve" else "오늘까지"
    return persona.todo_nag.format(title=todo.title, when=when), "angry" if kind == "day" else "thinking"


def compose_briefing(persona: Persona, events: list[Event], urgent: list[Todo], today: date) -> tuple[str, str] | None:
    """(bubble text, spoken headline) for today's briefing, or None when there is nothing to say."""

    if not events and not urgent:
        return None
    parts, headline = [], ""
    if events:
        headline = persona.briefing.format(count=len(events))
        parts.append(headline)
        parts += [f"· {'하루 종일' if e.all_day else e.start.strftime('%H:%M')} {e.title}" for e in events[:BRIEFING_MAX_EVENTS]]
        if len(events) > BRIEFING_MAX_EVENTS:
            parts.append(f"· 외 {len(events) - BRIEFING_MAX_EVENTS}개")
    if urgent:
        if not headline:
            headline = "오늘 챙겨야 할 일이 있어요."
            parts.append(headline)
        parts.append("할 일: " + ", ".join(f"{t.title}({t.d_day(today)})" for t in urgent[:BRIEFING_MAX_TODOS])
                     + (f" 외 {len(urgent) - BRIEFING_MAX_TODOS}개" if len(urgent) > BRIEFING_MAX_TODOS else ""))
    return "\n".join(parts), headline


def spoken_hour(hour: int) -> str:
    """0 -> '새벽 12시', 9 -> '오전 9시', 12 -> '낮 12시', 15 -> '오후 3시', 19 -> '저녁 7시', 22 -> '밤 10시'."""

    if hour == 12:
        return "낮 12시"
    word = "새벽" if hour < 6 else "오전" if hour < 12 else "오후" if hour < 18 else "저녁" if hour < 21 else "밤"
    return f"{word} {hour % 12 or 12}시"


def chime_line(persona: Persona, now: datetime, rng=random) -> tuple[str, str]:
    """(text, expression) for the on-the-hour chime."""

    return rng.choice(persona.chime).format(hour=spoken_hour(now.hour)), "neutral"


def holiday_line(persona: Persona, holiday: Holiday) -> tuple[str, str]:
    """(text, expression) for a holiday or the first day of a season."""

    template = persona.holiday if holiday.kind == "holiday" else persona.season
    return template.format(name=holiday.name), "happy"


def timer_line(persona: Persona, timer: FocusTimer, event: str) -> tuple[str, str]:
    """(text, expression) for a focus timer phase change ("focus_done", "break_done", "all_done")."""

    line = {
        "focus_done": lambda: persona.focus_done.format(minutes=timer.break_minutes),
        "break_done": lambda: persona.break_done.format(minutes=timer.focus_minutes),
        "all_done": lambda: persona.all_done,
    }[event]()
    return line, "happy" if event != "break_done" else "neutral"


def price_text(persona: Persona, title: str, price: int, mall: str) -> str:
    line = persona.price_alert if mall else persona.price_alert.replace("({mall}) ", "").replace(" ({mall})", "")
    return line.format(title=title, price=won(price), mall=mall)


def price_alert_line(persona: Persona, result: CheckResult) -> str:
    offer = result.offer  # callers announce only results that have an offer
    return price_text(persona, result.watch.label, offer.price, offer.mall)


def presence_line(persona: Persona, kind: str, minutes: int) -> tuple[str, str]:
    """(text, expression) for a presence event: "welcome_back", "break" or "water"."""

    if kind == "welcome_back":
        return persona.welcome_back.format(minutes=duration_text(minutes)), "happy"
    if kind == "break":
        return persona.take_break.format(minutes=duration_text(minutes)), "thinking"
    return persona.drink_water, "neutral"


def game_line(persona: Persona, kind: str, game: str, minutes: int, tip: str = "") -> tuple[str, str]:
    """(text, expression) for a game: "start" (minutes played yesterday), "long" (this session), "end" (today)."""

    if kind == "start":
        again = minutes >= GAME_AGAIN_MIN
        line, expression = (persona.game_again, "surprised") if again else (persona.game_start, "happy")
    else:
        line, expression = (persona.game_long, "thinking") if kind == "long" else (persona.game_end, "happy")
    text = line.format(game=game, minutes=duration_text(minutes))
    if tip:
        text += "\n" + (persona.game_tip if kind == "start" else persona.game_review).format(tip=tip)
    return text, expression


def with_weather(briefing: tuple[str, str] | None, weather: str | None) -> tuple[str, str] | None:
    """Append the weather line to the briefing; weather alone still makes a briefing."""

    if not weather:
        return briefing
    if briefing is None:
        return weather, weather
    text, headline = briefing
    return f"{text}\n{weather}", f"{headline} {weather}"


def compose_wrapup(persona: Persona, focus: tuple[int, int], done: list[Todo], tomorrow: list[Event],
                   games: Sequence[tuple[str, int]] = ()) -> tuple[str, str]:
    """(bubble text, spoken headline) for the evening wrap-up: focus blocks, finished to-dos, games, tomorrow."""

    count, minutes = focus
    parts = [persona.wrapup]
    if count:
        parts.append(f"· 집중 {count}번, {duration_text(minutes)}")
    if done:
        names = ", ".join(todo.title for todo in done[:WRAPUP_MAX_DONE])
        more = f" 외 {len(done) - WRAPUP_MAX_DONE}개" if len(done) > WRAPUP_MAX_DONE else ""
        parts.append(f"· 끝낸 일 {len(done)}개: {names}{more}")
    if not count and not done:
        parts.append("· 오늘은 기록된 집중이나 끝낸 일이 없어요.")
    if games:
        names = ", ".join(name for name, _minutes in games[:WRAPUP_MAX_GAMES])
        more = f" 외 {len(games) - WRAPUP_MAX_GAMES}개" if len(games) > WRAPUP_MAX_GAMES else ""
        parts.append(f"· 게임 {duration_text(sum(minutes for _name, minutes in games))}: {names}{more}")
    if tomorrow:
        first = tomorrow[0]
        when = "하루 종일" if first.all_day else first.start.strftime("%H:%M")
        parts.append(f"· 내일 첫 일정: {when} {first.title}" + (f" (총 {len(tomorrow)}개)" if len(tomorrow) > 1 else ""))
    else:
        parts.append("· 내일은 일정이 없어요.")
    return "\n".join(parts), persona.wrapup


def level_up_line(persona: Persona, level: int) -> tuple[str, str]:
    """(text, expression) when closeness reaches level 1-3 (친근, 가까움, 단짝)."""

    lines = persona.level_up
    return lines[min(max(level, 1), len(lines)) - 1], "shy"


def occasion_line(persona: Persona, kind: str, days: int) -> tuple[str, str]:
    """(text, expression) for the user's birthday or a days-together milestone."""

    if kind == "birthday":
        return persona.birthday, "happy"
    return persona.together.format(days=days), "happy"


def downloads_line(count: int, has_preview: bool) -> str:
    if has_preview:
        return f"다운로드 폴더에 정리 안 된 파일이 {count}개 쌓였어요. 아래처럼 정리해 둘까요?"
    return f"다운로드 폴더에 정리 안 된 파일이 {count}개 쌓였어요. 정리하려면 매체코드랑 같이 말해 주세요."


def clipboard_line(kind: str, title: str, when: str) -> str:
    if kind == "price":
        return "복사한 상품 링크, 가격 내려가면 알려 드릴까요? 아래에서 골라 주세요."
    return f"복사한 내용에 날짜가 있어요. '{title}' {when} 일정으로 넣을까요?"


def day_line(persona: Persona, count: int) -> str:
    """What she says at the foot of the schedule window: today's events, or a day off."""

    return persona.briefing.format(count=count) if count else get_kit(persona.id).free_day
