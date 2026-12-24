from __future__ import annotations

import sqlite3
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from ..db import connect
from .catalog import clean_exe


@dataclass(frozen=True)
class GameRecord:
    id: int
    name: str
    program: str  # set for games the user added
    today: int    # minutes
    week: int     # minutes in the last 7 days, today included
    total: int    # minutes


class GameStore:
    """Games the user played or added, and seconds played per day. Stored in companion.sqlite3."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS games ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, program TEXT NOT NULL DEFAULT '')")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS game_days ("
                "game_id INTEGER NOT NULL, day TEXT NOT NULL, seconds INTEGER NOT NULL, PRIMARY KEY (game_id, day))")

    def _connect(self) -> AbstractContextManager[sqlite3.Connection]:
        return connect(self.db_path)

    def add_custom(self, name: str, program: str) -> None:
        """Watch a program the catalog does not know. Raises ValueError with a message for the user."""

        name, program = name.strip(), clean_exe(program)
        if not name or not program:
            raise ValueError("게임 이름과 실행 파일 이름을 모두 적어 주세요.")
        with self._connect() as conn:
            taken = conn.execute("SELECT name FROM games WHERE lower(program) = lower(?) AND name != ?",
                                 (program, name)).fetchone()
            if taken:
                raise ValueError(f"{program}은(는) 이미 '{taken[0]}'(으)로 등록돼 있어요.")
            conn.execute("INSERT INTO games (name, program) VALUES (?, ?) "
                         "ON CONFLICT (name) DO UPDATE SET program = excluded.program", (name, program))

    def custom(self) -> list[tuple[str, str]]:
        with self._connect() as conn:
            return conn.execute("SELECT name, program FROM games WHERE program != ''").fetchall()

    def add_time(self, name: str, day: date, seconds: int) -> None:
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO games (name) VALUES (?)", (name,))
            conn.execute("INSERT INTO game_days (game_id, day, seconds) SELECT id, ?, ? FROM games WHERE name = ? "
                         "ON CONFLICT (game_id, day) DO UPDATE SET seconds = seconds + excluded.seconds",
                         (day.isoformat(), int(seconds), name))

    def minutes(self, name: str, day: date) -> int:
        return dict(self.played_on(day)).get(name, 0)

    def played_on(self, day: date) -> list[tuple[str, int]]:
        """(game, minutes) that day, longest first; under a minute is left out."""

        with self._connect() as conn:
            return conn.execute(
                "SELECT name, seconds / 60 FROM game_days JOIN games ON games.id = game_id "
                "WHERE day = ? AND seconds >= 60 ORDER BY seconds DESC", (day.isoformat(),)).fetchall()

    def records(self, today: date) -> list[GameRecord]:
        """Every game, the most played this week first."""

        week = (today - timedelta(days=6)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, program, "
                "COALESCE(SUM(CASE WHEN day = ? THEN seconds END), 0) / 60, "
                "COALESCE(SUM(CASE WHEN day >= ? THEN seconds END), 0) / 60 AS week, "
                "COALESCE(SUM(seconds), 0) / 60 AS total "
                "FROM games LEFT JOIN game_days ON games.id = game_id GROUP BY games.id "
                "ORDER BY week DESC, total DESC, name", (today.isoformat(), week)).fetchall()
        return [GameRecord(*row) for row in rows]

    def delete(self, item_id: int) -> None:
        """Forget the game: its play time, and its program if the user added it."""

        with self._connect() as conn:
            conn.execute("DELETE FROM game_days WHERE game_id = ?", (item_id,))
            conn.execute("DELETE FROM games WHERE id = ?", (item_id,))
