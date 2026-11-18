"""SQLite storage layer for pomo.

The database lives outside the repository (see :func:`db_path`) so that it is
never part of the git history.  It holds four tables:

``pomos``   one row per session (id/at/mins/tag/mark/done/flow/days_done)
``days``    per-day, per-hour minute buckets (day/hour/minutes)
``states``  state transitions (at/state)
``meta``    small key/value store (running id/pid, ...)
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
    id        TEXT PRIMARY KEY,
    at        TEXT NOT NULL,
    mins      REAL NOT NULL,
    tag       TEXT,
    mark      TEXT,
    done      INTEGER NOT NULL DEFAULT 0,
    flow      INTEGER NOT NULL DEFAULT 0,
    days_done INTEGER NOT NULL DEFAULT 0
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
    _migrate(conn)
    conn.commit()
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Bring databases created before flow mode up to the current schema."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(pomos)")}
    if "flow" not in columns:
        conn.execute("ALTER TABLE pomos ADD COLUMN flow INTEGER NOT NULL DEFAULT 0")

    if "days_done" not in columns:
        conn.execute(
            "ALTER TABLE pomos ADD COLUMN days_done INTEGER NOT NULL DEFAULT 0"
        )
        # ``days`` used to be folded up to a meta cursor.  Mark everything
        # already covered so the new per-row flag does not double count it.
        cursor_at = get_meta(conn, "days_cursor_at")
        cursor_id = get_meta(conn, "days_cursor_id")
        if cursor_at and cursor_id:
            conn.execute(
                "UPDATE pomos SET days_done = 1 WHERE done = 1 AND "
                "(at < ? OR (at = ? AND id <= ?))",
                (cursor_at, cursor_at, cursor_id),
            )
        elif conn.execute("SELECT 1 FROM days LIMIT 1").fetchone():
            conn.execute("UPDATE pomos SET days_done = 1 WHERE done = 1")
        conn.execute("DELETE FROM meta WHERE key IN ('days_cursor_at', 'days_cursor_id')")

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_pomos_days_done ON pomos(done, days_done)"
    )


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
    flow: bool = False,
) -> sqlite3.Row:
    """Record a session *before* the timer starts.

    Flow sessions start with ``mins = 0``; :func:`finish_flow` fills in the
    actual minutes when the user stops them.
    """
    stamp = iso(at or now())
    pomo_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO pomos(id, at, mins, tag, mark, done, flow, days_done) "
        "VALUES(?, ?, ?, ?, ?, 0, ?, 0)",
        (pomo_id, stamp, float(minutes), tag or None, mark or None, 1 if flow else 0),
    )
    conn.commit()
    return conn.execute("SELECT * FROM pomos WHERE id = ?", (pomo_id,)).fetchone()


def get_pomo(conn: sqlite3.Connection, pomo_id: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM pomos WHERE id = ?", (pomo_id,)).fetchone()


def set_done(conn: sqlite3.Connection, pomo_id: str, done: bool = True) -> None:
    conn.execute("UPDATE pomos SET done = ? WHERE id = ?", (1 if done else 0, pomo_id))
    conn.commit()


def finish_flow(
    conn: sqlite3.Connection,
    pomo_id: str,
    minutes: float,
    done: bool = True,
) -> None:
    """Close a flow with its actual minutes.

    ``done=True`` is a completed flow; ``done=False`` is a skipped flow.  A
    skipped flow keeps ``done = 0`` so it is excluded from statistics and the
    ``days`` rollup, while its real duration is still visible in the record.
    """
    conn.execute(
        "UPDATE pomos SET mins = ?, done = ?, days_done = 0 "
        "WHERE id = ? AND flow = 1",
        (max(0.0, float(minutes)), 1 if done else 0, pomo_id),
    )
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
