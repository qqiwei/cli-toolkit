"""SQLite storage layer for pomo.

The database lives outside the repository (see :func:`db_path`) so that it is
never part of the git history.  It holds five tables:

``pomos``    one row per session (id/at/mins/tag/mark/done/days_done)
``days``     per-day, per-hour minute buckets (day/hour/minutes)
``states``   state transitions (at/state)
``settings`` user tunables declared in :mod:`pomo.config` (seeded on open)
``meta``     runtime state only (running id/pid), empty while idle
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

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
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


def elapsed_minutes(start: datetime) -> int:
    """Whole minutes spent since ``start``.

    Time is recorded with a one-minute granularity; the value is rounded to
    the nearest minute and never drops below 1 for a session that ran at all.
    """
    seconds = max(0.0, (now() - start).total_seconds())
    return max(1, int(seconds / 60.0 + 0.5))


def parse_iso(value: str) -> datetime:
    return datetime.strptime(value[:19], TIME_FMT)


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    target = Path(path) if path is not None else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate(conn)
    # Local import: config owns the tunables and their defaults.
    from . import config

    config.ensure_defaults(conn)
    conn.commit()
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Bring older databases up to the current schema."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(pomos)")}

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

    if "flow" in columns:
        # ``flow`` was a type flag; completed sessions are now identified only
        # by done + actual mins, so drop it.  SQLite < 3.35 cannot DROP COLUMN,
        # so fall back to rebuilding the table.
        try:
            conn.execute("ALTER TABLE pomos DROP COLUMN flow")
        except sqlite3.OperationalError:
            conn.executescript(
                """
                CREATE TABLE pomos_new (
                    id        TEXT PRIMARY KEY,
                    at        TEXT NOT NULL,
                    mins      REAL NOT NULL,
                    tag       TEXT,
                    mark      TEXT,
                    done      INTEGER NOT NULL DEFAULT 0,
                    days_done INTEGER NOT NULL DEFAULT 0
                );
                INSERT INTO pomos_new(id, at, mins, tag, mark, done, days_done)
                    SELECT id, at, mins, tag, mark, done, days_done FROM pomos;
                DROP TABLE pomos;
                ALTER TABLE pomos_new RENAME TO pomos;
                """
            )

    conn.execute("CREATE INDEX IF NOT EXISTS idx_pomos_at ON pomos(at)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_pomos_done_at ON pomos(done, at)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_pomos_days_done ON pomos(done, days_done)"
    )
    _migrate_settings(conn)


def _migrate_settings(conn: sqlite3.Connection) -> None:
    """Move tunables that older databases kept in ``meta`` into ``settings``.

    Idempotent: after the first run no tuning key is left in ``meta``, so the
    copy selects nothing.  ``meta`` keeps its runtime rows.  If a key somehow
    exists in both tables, the value already in ``settings`` wins.
    """
    from . import config

    keys = list(config.DEFAULTS)
    marks = ",".join("?" * len(keys))
    conn.execute(
        "INSERT OR IGNORE INTO settings(key, value) "
        f"SELECT key, value FROM meta WHERE key IN ({marks}) AND value IS NOT NULL",
        keys,
    )
    conn.execute(f"DELETE FROM meta WHERE key IN ({marks})", keys)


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
    """Record a session *before* the timer starts.

    Open-ended sessions start with ``mins = 0``; :func:`finish_session` fills
    in the actual minutes when the user stops them.
    """
    stamp = iso(at or now())
    pomo_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO pomos(id, at, mins, tag, mark, done, days_done) "
        "VALUES(?, ?, ?, ?, ?, 0, 0)",
        (pomo_id, stamp, float(minutes), tag or None, mark or None),
    )
    conn.commit()
    return conn.execute("SELECT * FROM pomos WHERE id = ?", (pomo_id,)).fetchone()


def get_pomo(conn: sqlite3.Connection, pomo_id: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM pomos WHERE id = ?", (pomo_id,)).fetchone()


def set_done(conn: sqlite3.Connection, pomo_id: str, done: bool = True) -> None:
    conn.execute("UPDATE pomos SET done = ? WHERE id = ?", (1 if done else 0, pomo_id))
    conn.commit()


UNSET = object()


def update_session_meta(
    conn: sqlite3.Connection,
    pomo_id: str,
    *,
    tag: object = UNSET,
    mark: object = UNSET,
) -> None:
    """Update tag/mark on a session, leaving omitted fields untouched."""
    fields = []
    params: list = []
    if tag is not UNSET:
        fields.append("tag = ?")
        params.append(tag or None)
    if mark is not UNSET:
        fields.append("mark = ?")
        params.append(mark or None)
    if not fields:
        return
    params.append(pomo_id)
    conn.execute(f"UPDATE pomos SET {', '.join(fields)} WHERE id = ?", params)
    conn.commit()


def finish_session(
    conn: sqlite3.Connection,
    pomo_id: str,
    minutes: float,
    done: bool = True,
) -> None:
    """Record the actual minutes and outcome of a finished session.

    ``minutes`` is always the time actually spent.  ``done=False`` keeps the
    record out of statistics and the ``days`` rollup while preserving its
    duration for history.
    """
    whole_minutes = max(1, int(float(minutes) + 0.5))
    conn.execute(
        "UPDATE pomos SET mins = ?, done = ?, days_done = 0 WHERE id = ?",
        (whole_minutes, 1 if done else 0, pomo_id),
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
