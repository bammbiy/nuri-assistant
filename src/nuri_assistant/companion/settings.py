from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

from ..classic.core.models import DEFAULT_RULE
from ..classic.core.scanner import DEFAULT_EXTENSIONS
from .llm import DEFAULT_MODEL, DEFAULT_OLLAMA_URL
from .personas import DEFAULT_PERSONA_ID


@dataclass(frozen=True)
class CompanionSettings:
    persona_id: str = DEFAULT_PERSONA_ID
    model: str = DEFAULT_MODEL
    ollama_url: str = DEFAULT_OLLAMA_URL
    user_name: str = ""
    history_limit: int = 20
    # Show the secretary picker every time the app starts.
    pick_on_start: bool = True
    # Date (YYYY-MM-DD) of the last morning briefing, so it runs once a day.
    last_briefing: str = ""
    # Price watching: API keys stay in this local file only.
    naver_client_id: str = ""
    naver_client_secret: str = ""
    price_check_minutes: int = 60
    # Japanese voice through a local VOICEVOX-compatible engine.
    voice_enabled: bool = False
    voice_url: str = "http://127.0.0.1:50021"
    voice_ids: dict = field(default_factory=dict)  # persona id -> engine style id
    # "bust" (upper body, default) or "full" (full body, taller window).
    display_mode: str = "bust"
    # File renaming from chat ("파일 정리 설정" window): name rule, default media code, file types,
    # and whether files already named by the rule are left alone (numbering continues after them).
    rename_rule: str = DEFAULT_RULE
    rename_media: str = ""
    rename_extensions: list = field(default_factory=lambda: list(DEFAULT_EXTENSIONS))
    rename_skip_named: bool = True
    # Daily routine ("생활 알림 설정" window). Times are "HH:MM"; "" means at start-up (briefing) or off.
    briefing_time: str = ""
    wrapup_time: str = "18:00"
    last_wrapup: str = ""
    # Weather in the morning briefing (Open-Meteo, free, no key); off until a city is set.
    weather_city: str = ""
    weather_lat: float | None = None
    weather_lon: float | None = None
    # Presence (Windows: time since the last key/mouse input only). 0 turns a reminder off.
    presence_enabled: bool = True
    away_minutes: int = 30
    break_reminder_minutes: int = 60
    water_reminder_minutes: int = 90
    # Special days: the user's birthday "MM-DD" and the first day with the app (set on first start).
    user_birthday: str = ""
    first_met: str = ""
    last_occasion: str = ""
    # Opt-in PC watching: nudge when documents pile up in Downloads; suggest from copied text.
    downloads_watch: bool = False
    downloads_threshold: int = 10
    clipboard_watch: bool = False
    last_downloads_nudge: str = ""
    # How chatty the character is on her own ("많이"/"보통"/"조금"/"끄기" idle talk) and which
    # optional lines she says. Schedule, to-do, timer and price alerts are never silenced here.
    chatter: str = "보통"
    notify_welcome: bool = True
    notify_level_up: bool = True
    notify_occasion: bool = True
    # A full-screen app in front (game, video): no optional lines and no re-raising over it.
    fullscreen_quiet: bool = True
    # Games (Windows, program names only): lines at the start and end, a nudge every N minutes (0 = off),
    # and whether that nudge may come up over a full-screen game for a few seconds.
    game_watch: bool = True
    game_tips: bool = True  # add a general tip to the start and end lines
    game_nag_minutes: int = 120
    game_over_fullscreen: bool = False
    privacy_shown: bool = False
    # Optional extras: a line on the hour (8-23 o'clock), and a lighter app for slow PCs
    # (no voice, fewer idle animations, shorter context for the model).
    hourly_chime: bool = False
    last_chime: str = ""
    light_mode: bool = False
    animated: bool = True  # moving 2.5D character (needs Pillow; off in light mode and full-body view)
    sharp_display: bool = False  # DPI aware on scaled screens: crisp but smaller (dpi.py), applies at next start
    # Read-only calendar import (iCal addresses or .ics file paths, at most 3 used); the address is a secret.
    calendar_urls: list = field(default_factory=list)
    x: int | None = None
    y: int | None = None


def load_settings(path: Path) -> CompanionSettings:
    """Read companion.json; an unreadable file is kept as companion.json.bak, not overwritten later."""

    if not path.exists():
        return CompanionSettings()
    data = None
    try:
        raw = path.read_bytes()
        # Notepad may save with a BOM or in the Korean ANSI code page (cp949).
        for encoding in ("utf-8-sig", "cp949"):
            try:
                data = json.loads(raw.decode(encoding))
                break
            except ValueError:
                continue
    except OSError:
        return CompanionSettings()
    if not isinstance(data, dict):
        _keep_backup(path)
        return CompanionSettings()
    known = {field.name for field in fields(CompanionSettings)}
    values = {key: value for key, value in data.items() if key in known}
    if "calendar_urls" in values:
        raw_urls = values["calendar_urls"]
        if isinstance(raw_urls, str):
            raw_urls = raw_urls.splitlines()
        values["calendar_urls"] = [str(u).strip() for u in raw_urls if str(u).strip()] if isinstance(raw_urls, list) else []
    return replace(CompanionSettings(), **values)


def save_settings(path: Path, settings: CompanionSettings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")


def _keep_backup(path: Path) -> None:
    backup = path.with_name(path.name + ".bak")
    if not backup.exists():
        try:
            backup.write_bytes(path.read_bytes())
        except OSError:
            pass
