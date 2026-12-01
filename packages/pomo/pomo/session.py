"""Session handling: start, inspect and stop the single running session."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from . import config, db, i18n
from .duration import fmt_minutes
from .i18n import display_width, pad, tr

RUNNING_ID = "running_id"
RUNNING_PID = "running_pid"
PKG_ROOT = str(Path(__file__).resolve().parent.parent)
LABEL_WIDTH = 10  # defaults; the live values are in the settings table
PROGRESS_WIDTH = 24
KILL_GRACE_SECONDS = 3.0


class AlreadyRunning(RuntimeError):
    def __init__(self, info: dict):
        super().__init__("a session is already running")
        self.info = info


def pid_alive(pid: int) -> bool:
    """True when ``pid`` exists and still belongs to a pomo process."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # The pid may have been recycled by an unrelated process.
    try:
        out = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout
    except Exception:  # noqa: BLE001 - ps is a heuristic only
        return True
    return "pomo" in out


def _clear(conn: sqlite3.Connection) -> None:
    db.del_meta(conn, RUNNING_ID, RUNNING_PID)
    conn.commit()


def get_running(conn: sqlite3.Connection) -> Optional[dict]:
    """Return info about the running pomo, or None. Stale state is cleaned up."""
    pomo_id = db.get_meta(conn, RUNNING_ID)
    pid_raw = db.get_meta(conn, RUNNING_PID)
    if not pomo_id or not pid_raw:
        if pomo_id or pid_raw:
            _clear(conn)
        return None

    pid = int(pid_raw)
    row = db.get_pomo(conn, pomo_id)
    if row is None or row["done"]:
        _clear(conn)
        return None
    if not pid_alive(pid):
        _clear(conn)
        return None

    return _build_info(row, pid)


def _build_info(row: sqlite3.Row, pid: Optional[int]) -> dict:
    started = db.parse_iso(row["at"])
    elapsed = max(0.0, (db.now() - started).total_seconds() / 60.0)
    target = float(row["mins"])
    flow = target <= 0
    if flow:
        remaining = None
        progress = None
    else:
        elapsed = min(elapsed, max(target, 0.0))
        remaining = max(0.0, target - elapsed)
        progress = 1.0 if target <= 0 else min(1.0, elapsed / target)
    return {
        "id": row["id"],
        "at": started,
        "mins": target,
        "tag": row["tag"],
        "mark": row["mark"],
        "pid": pid,
        "flow": flow,
        "elapsed": elapsed,
        "remaining": remaining,
        "progress": progress,
    }


def progress_bar(ratio: float, width: int = PROGRESS_WIDTH) -> str:
    filled = int(round(max(0.0, min(1.0, ratio)) * width))
    return "█" * filled + "░" * (width - filled)


def _row(label: str, value: str, width: int = LABEL_WIDTH) -> str:
    return f"  {pad(label, width)}{value}"


def format_running(
    info: dict,
    header: Optional[str] = None,
    label_width: int = LABEL_WIDTH,
    progress_width: int = PROGRESS_WIDTH,
) -> str:
    """Shared renderer used by ``pomo`` (no args), duplicate starts and ``-k``."""
    if info.get("flow"):
        lines = [
            header or tr("running.flow_header"),
            _row(tr("running.elapsed"), tr("running.elapsed_value", value=info["elapsed"]), label_width),
            _row(tr("running.started"), info["at"].strftime("%Y-%m-%d %H:%M:%S"), label_width),
        ]
        if info.get("tag"):
            lines.append(_row("tag", str(info["tag"]), label_width))
        if info.get("mark"):
            lines.append(_row("mark", str(info["mark"]), label_width))
        if info.get("pid"):
            lines.append(_row("pid", str(info["pid"]), label_width))
        return "\n".join(lines)

    lines = [
        header or tr("running.header"),
        _row(
            tr("running.target"),
            tr(
                "running.target_value",
                short=fmt_minutes(info["mins"]),
                exact=info["mins"],
            ),
            label_width,
        ),
        _row(tr("running.elapsed"), tr("running.elapsed_value", value=info["elapsed"]), label_width),
        _row(tr("running.remaining"), fmt_minutes(info["remaining"]), label_width),
        _row(tr("running.started"), info["at"].strftime("%Y-%m-%d %H:%M:%S"), label_width),
        _row(
            tr("running.progress"),
            f"[{progress_bar(info['progress'], progress_width)}] {info['progress'] * 100:5.1f}%",
            label_width,
        ),
    ]
    if info.get("tag"):
        lines.append(_row("tag", str(info["tag"]), label_width))
    if info.get("mark"):
        lines.append(_row("mark", str(info["mark"]), label_width))
    if info.get("pid"):
        lines.append(_row("pid", str(info["pid"]), label_width))
    return "\n".join(lines)


def _spawn_runner(pomo_id: str) -> subprocess.Popen:
    log_file = db.log_path()
    log_file.parent.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["PYTHONPATH"] = PKG_ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    # The detached timer writes its log and popup in the language of this run.
    env["POMO_LANG"] = i18n.get_lang()

    handle = open(log_file, "a", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "pomo", "_run", pomo_id],
            stdin=subprocess.DEVNULL,
            stdout=handle,
            stderr=handle,
            cwd=PKG_ROOT,
            env=env,
            start_new_session=True,  # detach: survives closing the terminal
            close_fds=True,
        )
    finally:
        handle.close()
    return proc


def start(
    conn: sqlite3.Connection,
    minutes: float,
    tag: Optional[str] = None,
    mark: Optional[str] = None,
    flow: bool = False,
) -> dict:
    """Record the session in the database, then launch the detached runner."""
    running = get_running(conn)
    if running:
        raise AlreadyRunning(running)

    row = db.insert_pomo(
        conn,
        0.0 if flow else minutes,
        tag=tag,
        mark=mark,
    )
    try:
        proc = _spawn_runner(row["id"])
    except Exception:
        db.delete_pomo(conn, row["id"])
        raise

    db.set_meta(conn, RUNNING_ID, row["id"])
    db.set_meta(conn, RUNNING_PID, str(proc.pid))
    conn.commit()

    info = _build_info(row, proc.pid)
    if not flow:
        info["end_at"] = info["at"] + timedelta(minutes=float(minutes))
    return info


def _terminate(pid: int, grace: float = KILL_GRACE_SECONDS) -> None:
    """Signal the runner *and* its notification child (same process group)."""
    try:
        os.killpg(pid, 15)
    except ProcessLookupError:
        return
    except OSError:
        try:
            os.kill(pid, 15)
        except ProcessLookupError:
            return
    deadline = time.time() + grace
    while time.time() < deadline and pid_alive(pid):
        time.sleep(0.05)
    if pid_alive(pid):
        try:
            os.killpg(pid, 9)
        except OSError:
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass


def kill(conn: sqlite3.Connection, done: bool = True) -> Optional[dict]:
    """Terminate the running session and record its actual elapsed minutes.

    ``done=True`` records the session as completed; ``done=False`` discards it
    from statistics while keeping the real duration in the record.  Both fixed
    pomodoros and flows go through the same path.
    """
    running = get_running(conn)
    if not running:
        return None

    pid = running.get("pid") or 0
    if pid:
        _terminate(pid, config.get_float(conn, "kill_grace_seconds"))

    minutes = db.elapsed_minutes(running["at"])
    db.finish_session(conn, running["id"], minutes, done=done)
    running["mins"] = minutes
    running["elapsed"] = minutes
    running["done"] = 1 if done else 0

    _clear(conn)
    return running


def format_started(info: dict, label_width: int = LABEL_WIDTH) -> str:
    if info.get("flow"):
        lines = [
            tr("start.flow_header"),
            _row(tr("start.started"), info["at"].strftime("%Y-%m-%d %H:%M:%S"), label_width),
        ]
        hint = tr("start.flow_pid_hint")
    else:
        lines = [
            tr("start.header"),
            _row(tr("start.target"), fmt_minutes(info["mins"]), label_width),
            _row(tr("start.end"), info["end_at"].strftime("%Y-%m-%d %H:%M:%S"), label_width),
        ]
        hint = tr("start.pid_hint")

    if info.get("tag"):
        lines.append(_row("tag", str(info["tag"]), label_width))
    if info.get("mark"):
        lines.append(_row("mark", str(info["mark"]), label_width))
    lines.append(
        _row(
            "pid",
            tr("start.pid_value", pid=info["pid"], hint=hint),
            label_width,
        )
    )
    return "\n".join(lines)


def today_rows(conn: sqlite3.Connection, day: Optional[datetime] = None) -> list:
    day = day or db.now()
    start = day.replace(hour=0, minute=0, second=0)
    end = start + timedelta(days=1)
    return conn.execute(
        "SELECT * FROM pomos WHERE at >= ? AND at < ? ORDER BY at, rowid",
        (db.iso(start), db.iso(end)),
    ).fetchall()


def _day_entries(conn: sqlite3.Connection, day: datetime, running_id) -> tuple:
    """Collect one calendar day: ``(count, done, minutes, rendered entries)``."""
    rows = today_rows(conn, day)
    finished = [row for row in rows if row["done"]]
    total = sum(float(row["mins"]) for row in finished)

    entries = []
    for row in rows:
        begin = db.parse_iso(row["at"])
        running = row["id"] == running_id
        status = "✓" if row["done"] else ("…" if running else "×")
        extras = []
        if row["tag"]:
            extras.append(str(row["tag"]))
        if row["mark"]:
            extras.append(str(row["mark"]))
        suffix = "  " + "\t\t".join(extras) if extras else ""

        if float(row["mins"]) <= 0 and not row["done"]:
            if running:
                elapsed = max(0.0, (db.now() - begin).total_seconds() / 60.0)
                end_text = "..."
                description = tr("today.flow_running", elapsed=elapsed)
            else:
                end_text = "?"
                description = tr("today.flow_unfinished")
        else:
            end = begin + timedelta(minutes=float(row["mins"]))
            end_text = end.strftime("%H:%M")
            description = fmt_minutes(float(row["mins"]))

        time_text = f"{begin.strftime('%H:%M')}-{end_text}"
        entries.append((status, time_text, description, suffix))
    return len(rows), len(finished), total, entries


def _render_entries(entries: list) -> list:
    if not entries:
        return []
    width = max(display_width(entry[2]) for entry in entries)
    time_width = max(display_width(entry[1]) for entry in entries)
    lines = []
    for status, time_text, description, suffix in entries:
        lines.append(
            f"  {status} {pad(time_text, time_width)}  "
            f"{pad(description, width)}{suffix}".rstrip()
        )
    return lines


def format_today(conn: sqlite3.Connection, day: Optional[datetime] = None) -> str:
    day = day or db.now()
    count, done, total, entries = _day_entries(
        conn, day, db.get_meta(conn, "running_id")
    )
    header = tr(
        "today.header_one" if count == 1 else "today.header",
        date=day.strftime("%Y-%m-%d"),
        count=count,
    )
    if not count:
        return header + "\n" + tr("today.empty")

    lines = [tr("today.summary", header=header, done=done, mins=fmt_minutes(total))]
    lines.extend(_render_entries(entries))
    return "\n".join(lines)


def format_recent(conn: sqlite3.Connection, days: int, day: Optional[datetime] = None) -> str:
    """Bare ``pomo``: the last ``days`` calendar days of records, newest first.

    ``days == 1`` keeps the single-day "today" block unchanged; larger values
    print one compact block per day (today first) plus a total line (settings
    ``status_days``).
    """
    if days <= 1:
        return format_today(conn, day)

    start_day = (day or db.now()).replace(hour=0, minute=0, second=0, microsecond=0)
    running_id = db.get_meta(conn, "running_id")
    blocks = []
    total_count = 0
    total_done = 0
    total_minutes = 0.0
    for offset in range(days):
        current = start_day - timedelta(days=offset)
        count, done, minutes, entries = _day_entries(conn, current, running_id)
        total_count += count
        total_done += done
        total_minutes += minutes

        header = tr(
            "days.header_one" if count == 1 else "days.header",
            date=current.strftime("%Y-%m-%d"),
            count=count,
        )
        if not count:
            blocks.append(header + "\n" + tr("days.empty"))
            continue
        lines = [tr("days.summary", header=header, done=done, mins=fmt_minutes(minutes))]
        lines.extend(_render_entries(entries))
        blocks.append("\n".join(lines))

    blocks.append(
        tr(
            "days.total",
            days=days,
            count=total_count,
            done=total_done,
            mins=fmt_minutes(total_minutes),
        )
    )
    return "\n".join(blocks)
