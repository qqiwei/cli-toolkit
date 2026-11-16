"""SQLite storage layer for pomo.

The database lives outside the repository (see :func:`db_path`) so that it is
never part of the git history.  It holds four tables:

``pomos``   one row per pomo session (id/at/mins/tag/mark/done)
``days``    per-day, per-hour minute buckets (day/hour/minutes)
``states``  state transitions (at/state)
``meta``    small key/value store (running pid, days cursor, ...)
"""

from __future__ import annotations

import os
import sqlite3
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

APP_NAME = "pomo"
TIME_FMT = "%Y-%m-%dT%H:%M:%S"

SCHEMA = """
CREATE TABLE IF NOT EXISTS pomos (
    id   TEXT PRIMARY KEY,
    at   TEXT NOT NULL,
    mins REAL NOT NULL,
    tag  TEXT,
    mark TEXT,
    done INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_pomos_at ON pomos(at);
CREATE INDEX IF NOT EXISTS idx_pomos_done_at ON pomos(done, at);

CREATE TABLE IF NOT EXISTS days (
    day     TEXT NOT NULL,
    hour    INTEGER NOT NULL,
    minutes REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (day, hour)
);

CREATE TABLE IF NOT EXISTS states (
    at    TEXT PRIMARY KEY,
    state TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def data_dir() -> Path:
    """Directory holding the database and the background runner log."""
    env = os.environ.get("POMO_DATA_DIR")
    if env:
        return Path(env).expanduser()
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / APP_NAME


def db_path() -> Path:
    """Path of the sqlite database (override with ``POMO_DB``)."""
    env = os.environ.get("POMO_DB")
    if env:
        return Path(env).expanduser()
    return data_dir() / "pomo.db"


def log_path() -> Path:
    """Runner log, kept next to the database file."""
    return db_path().parent / "pomo.log"


def now() -> datetime:
    """Current local time, truncated to seconds."""
    return datetime.now().replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.strftime(TIME_FMT)


def parse_iso(value: str) -> datetime:
    return datetime.strptime(value[:19], TIME_FMT)


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    target = Path(path) if path is not None else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


# ---------------------------------------------------------------- meta helpers


def get_meta(conn: sqlite3.Connection, key: str, default: Optional[str] = None) -> Optional[str]:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row is not None else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def del_meta(conn: sqlite3.Connection, *keys: str) -> None:
    for key in keys:
        conn.execute("DELETE FROM meta WHERE key = ?", (key,))


# --------------------------------------------------------------- pomos helpers


def insert_pomo(
    conn: sqlite3.Connection,
    minutes: float,
    tag: Optional[str] = None,
    mark: Optional[str] = None,
    at: Optional[datetime] = None,
) -> sqlite3.Row:
    """Record a pomo *before* the timer starts."""
    stamp = iso(at or now())
    pomo_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO pomos(id, at, mins, tag, mark, done) VALUES(?, ?, ?, ?, ?, 0)",
        (pomo_id, stamp, float(minutes), tag or None, mark or None),
    )
    conn.commit()
    return conn.execute("SELECT * FROM pomos WHERE id = ?", (pomo_id,)).fetchone()


def get_pomo(conn: sqlite3.Connection, pomo_id: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM pomos WHERE id = ?", (pomo_id,)).fetchone()


def set_done(conn: sqlite3.Connection, pomo_id: str, done: bool = True) -> None:
    conn.execute("UPDATE pomos SET done = ? WHERE id = ?", (1 if done else 0, pomo_id))
    conn.commit()


def delete_pomo(conn: sqlite3.Connection, pomo_id: str) -> None:
    conn.execute("DELETE FROM pomos WHERE id = ?", (pomo_id,))
    conn.commit()


def rows_between(conn: sqlite3.Connection, start: datetime, end: Optional[datetime] = None) -> Iterable[sqlite3.Row]:
    end = end or now()
    return conn.execute(
        "SELECT * FROM pomos WHERE done = 1 AND at >= ? AND at <= ? ORDER BY at",
        (iso(start), iso(end)),
    ).fetchall()


def add_day_minutes(conn: sqlite3.Connection, buckets: dict) -> None:
    """Upsert ``{(day, hour): minutes}`` into the days table."""
    conn.executemany(
        "INSERT INTO days(day, hour, minutes) VALUES(?, ?, ?) "
        "ON CONFLICT(day, hour) DO UPDATE SET minutes = minutes + excluded.minutes",
        [(day, hour, minutes) for (day, hour), minutes in buckets.items()],
    )
