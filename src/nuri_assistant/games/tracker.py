"""When a game starts, runs long and ends: pure logic fed one look at the process list at a time."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta

from .catalog import Game

BACKGROUND_LIMIT = timedelta(minutes=10)  # behind other windows for longer than this is not playing
LONGEST_STEP = timedelta(minutes=2)  # a longer gap between looks means the PC slept
SAVE_EVERY_S = 60


class GameTracker:
    """``update`` returns events as (kind, game, value):

    "start" (0), "played" (seconds to add to the record), "long" (session minutes) and
    "end" (session minutes).
    """

    def __init__(self) -> None:
        self.game: Game | None = None
        self.recent: Game | None = None  # the game now, or the last one after it ended
        self._seconds = 0.0  # played in this session
        self._unsaved = 0.0
        self._nags = 0
        self._last_look: datetime | None = None
        self._last_present = datetime.min
        self._last_front: dict[Game, datetime] = {}
        self._known_pids: set[int] | None = None  # None until the first look

    @property
    def minutes(self) -> int:
        return int(self._seconds // 60)

    def update(self, now: datetime, games: Mapping[int, Game], front: int | None,
               nag_minutes: int = 0) -> list[tuple[str, Game, int]]:
        step = now - self._last_look if self._last_look else timedelta(0)
        self._last_look = now
        # A game that was just launched counts as in front: its window takes a while to come up.
        for pid, game in games.items():
            if pid == front or (self._known_pids is not None and pid not in self._known_pids):
                self._last_front[game] = now
        self._known_pids = set(games)

        events: list[tuple[str, Game, int]] = []
        active = self._active(now, games, front)
        if self.game is not None:
            slept = step > LONGEST_STEP
            if active == self.game and not slept:
                # Time between matches is not added: the game was away at the previous look.
                if self._last_present == now - step:
                    self._seconds += step.total_seconds()
                    self._unsaved += step.total_seconds()
                self._last_present = now
            away = now - self._last_present
            if (active is not None and active != self.game) or away >= timedelta(minutes=self.game.gap_minutes):
                events += self._close()
            elif self._unsaved >= SAVE_EVERY_S:
                events.append(self._take_played())
        if self.game is None and active is not None:
            self.game = self.recent = active
            self._seconds = self._unsaved = 0.0
            self._nags = 0
            self._last_present = now
            events.append(("start", active, 0))
        if self.game is not None and nag_minutes > 0 and self.minutes // nag_minutes > self._nags:
            self._nags = self.minutes // nag_minutes
            events.append(("long", self.game, self.minutes))
        return events

    def stop(self) -> list[tuple[str, Game, int]]:
        """The app closes or watching is switched off: hand over the unsaved time, without an "end"."""

        events = [event for event in self._close() if event[0] == "played"] if self.game else []
        self._last_look = self._known_pids = None
        self._last_front.clear()
        return events

    def _active(self, now: datetime, games: Mapping[int, Game], front: int | None) -> Game | None:
        if front in games:
            return games[front]
        recent = [game for game in games.values()
                  if now - self._last_front.get(game, datetime.min) <= BACKGROUND_LIMIT]
        if self.game in recent:
            return self.game
        return max(recent, key=lambda game: self._last_front[game], default=None)

    def _take_played(self) -> tuple[str, Game, int]:
        seconds, self._unsaved = round(self._unsaved), 0.0
        return "played", self.game, seconds

    def _close(self) -> list[tuple[str, Game, int]]:
        events = [self._take_played()] if self._unsaved else []
        events.append(("end", self.game, self.minutes))
        self.game = None
        return events
