"""Notices games being played: a word and a tip at the start and the end, a nudge after long play, a time record.

Mixed into ``MascotApp``; relies on its stores, settings, ``say``/``talk`` and ``_optional_ok``.
While a game runs only ``say`` is used: ``talk`` would load the local model (Japanese translation)
into the graphics memory the game needs.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from ...announcements import game_line
from ...games import Game, find_games, front_pid, running_programs
from .timing import GAME_LINE_WAIT_S, GAME_MIN_END, GAME_SHOW_MS


class GameMixin:
    def _game_step(self) -> None:
        if not self.settings.game_watch:
            self._stop_games()
            return
        programs = running_programs()
        if programs is None:
            return
        self._follow_games(find_games(programs, self.games.custom()), front_pid(), datetime.now())

    def _follow_games(self, games: dict[int, Game], front: int | None, now: datetime) -> None:
        for kind, game, value in self.game_tracker.update(now, games, front, self.settings.game_nag_minutes):
            if kind == "played":
                self.games.add_time(game.name, now.date(), value)
            elif kind != "end" or value >= GAME_MIN_END:
                # Only the newest line waits; an older one is out of date by then.
                self._game_notice = (kind, game, value, time.monotonic() + GAME_LINE_WAIT_S[kind])
            else:
                self._game_notice = None
        self._say_game_notice(now)

    def _stop_games(self) -> None:
        """Save what was played so far and forget the session (switched off, or the app closes)."""

        self._game_notice = None
        for _kind, game, seconds in self.game_tracker.stop():
            self.games.add_time(game.name, datetime.now().date(), seconds)

    def _say_game_notice(self, now: datetime) -> None:
        if self._game_notice is None:
            return
        kind, game, value, deadline = self._game_notice
        if time.monotonic() > deadline:
            self._game_notice = None
            return
        over_game = self._fullscreen and self.settings.game_over_fullscreen and kind == "long"
        if not over_game and not self._optional_ok():
            return
        if self.busy or self.card.visible or self.state() == "withdrawn":
            return
        self._game_notice = None
        if kind == "start":
            minutes = self.games.minutes(game.name, now.date() - timedelta(days=1))
        elif kind == "long":
            minutes = self.game_tracker.minutes
        else:  # just after midnight today's record is shorter than the session
            minutes = max(self.games.minutes(game.name, now.date()), value)
        tip = self.game_tips.pick(game.name, kind) if self.settings.game_tips and kind != "long" else ""
        text, expression = game_line(self.persona, kind, game.name, minutes, tip)
        if over_game:
            self.attributes("-topmost", True)
            self.after(GAME_SHOW_MS, self._back_behind_game)
        if self.game_tracker.game is None:
            self.talk(text, expression)
        else:
            self.say(text, expression)

    def _back_behind_game(self) -> None:
        if self._fullscreen:
            self.attributes("-topmost", False)
