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

from . import db, i18n
from .duration import fmt_minutes
from .i18n import pad, tr

RUNNING_ID = "running_id"
RUNNING_PID = "running_pid"
PKG_ROOT = str(Path(__file__).resolve().parent.parent)
LABEL_WIDTH = 10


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
    flow = bool(row["flow"])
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


def progress_bar(ratio: float, width: int = 24) -> str:
    filled = int(round(max(0.0, min(1.0, ratio)) * width))
    return "█" * filled + "░" * (width - filled)


def _row(label: str, value: str) -> str:
    return f"  {pad(label, LABEL_WIDTH)}{value}"


def format_running(info: dict, header: Optional[str] = None) -> str:
    """Shared renderer used by ``pomo`` (no args), duplicate starts and ``-k``."""
    if info.get("flow"):
        lines = [
            header or tr("running.flow_header"),
            _row(tr("running.elapsed"), tr("running.elapsed_value", value=info["elapsed"])),
            _row(tr("running.started"), info["at"].strftime("%Y-%m-%d %H:%M:%S")),
        ]
        if info.get("tag"):
            lines.append(_row("tag", str(info["tag"])))
        if info.get("mark"):
            lines.append(_row("mark", str(info["mark"])))
        if info.get("pid"):
            lines.append(_row("pid", str(info["pid"])))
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
        ),
        _row(tr("running.elapsed"), tr("running.elapsed_value", value=info["elapsed"])),
        _row(tr("running.remaining"), fmt_minutes(info["remaining"])),
        _row(tr("running.started"), info["at"].strftime("%Y-%m-%d %H:%M:%S")),
        _row(
            tr("running.progress"),
            f"[{progress_bar(info['progress'])}] {info['progress'] * 100:5.1f}%",
        ),
    ]
    if info.get("tag"):
        lines.append(_row("tag", str(info["tag"])))
    if info.get("mark"):
        lines.append(_row("mark", str(info["mark"])))
    if info.get("pid"):
        lines.append(_row("pid", str(info["pid"])))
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
        flow=flow,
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


def _terminate(pid: int) -> None:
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
    deadline = time.time() + 3.0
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


def kill(conn: sqlite3.Connection, complete: bool = True) -> Optional[dict]:
    """Terminate the running session.

    A pomodoro keeps ``done = 0`` (it was aborted).  A flow stores its actual
    elapsed minutes; ``complete=True`` marks it done, while ``complete=False``
    skips it and keeps ``done = 0`` so statistics ignore it.
    """
    running = get_running(conn)
    if not running:
        return None

    pid = running.get("pid") or 0
    if pid:
        _terminate(pid)

    if running.get("flow"):
        minutes = max(0.0, (db.now() - running["at"]).total_seconds() / 60.0)
        db.finish_flow(conn, running["id"], minutes, done=complete)
        running["mins"] = minutes
        running["elapsed"] = minutes
        running["done"] = 1 if complete else 0

    _clear(conn)
    return running


def format_started(info: dict) -> str:
    if info.get("flow"):
        lines = [
            tr("start.flow_header"),
            _row(tr("start.started"), info["at"].strftime("%Y-%m-%d %H:%M:%S")),
        ]
        hint = tr("start.flow_pid_hint")
    else:
        lines = [
            tr("start.header"),
            _row(tr("start.target"), fmt_minutes(info["mins"])),
            _row(tr("start.end"), info["end_at"].strftime("%Y-%m-%d %H:%M:%S")),
        ]
        hint = tr("start.pid_hint")

    if info.get("tag"):
        lines.append(_row("tag", str(info["tag"])))
    if info.get("mark"):
        lines.append(_row("mark", str(info["mark"])))
    lines.append(
        _row(
            "pid",
            tr("start.pid_value", pid=info["pid"], hint=hint),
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


def format_today(conn: sqlite3.Connection, day: Optional[datetime] = None) -> str:
    day = day or db.now()
    rows = today_rows(conn, day)
    header = tr(
        "today.header_one" if len(rows) == 1 else "today.header",
        date=day.strftime("%Y-%m-%d"),
        count=len(rows),
    )
    if not rows:
        return header + "\n" + tr("today.empty")

    finished = [row for row in rows if row["done"]]
    total = sum(float(row["mins"]) for row in finished)
    lines = [
        tr(
            "today.summary",
            header=header,
            done=len(finished),
            mins=fmt_minutes(total),
        )
    ]
    running_id = db.get_meta(conn, "running_id")
    for row in rows:
        begin = db.parse_iso(row["at"])
        status = "✓" if row["done"] else "…"
        extras = []
        if row["tag"]:
            extras.append(f"#{row['tag']}")
        if row["mark"]:
            extras.append(str(row["mark"]))
        suffix = "  " + "  ".join(extras) if extras else ""

        if row["flow"] and not row["done"]:
            if row["id"] == running_id:
                elapsed = max(0.0, (db.now() - begin).total_seconds() / 60.0)
                end_text = "..."
                label = tr("today.flow_running", elapsed=elapsed)
            elif float(row["mins"]) > 0:
                end = begin + timedelta(minutes=float(row["mins"]))
                end_text = end.strftime("%H:%M")
                label = tr("today.flow_skipped", mins=fmt_minutes(float(row["mins"])))
            else:
                end_text = "?"
                label = tr("today.flow_unfinished")
            lines.append(
                f"  {status} {begin.strftime('%H:%M')}-{end_text}  {label}{suffix}"
            )
            continue

        end = begin + timedelta(minutes=float(row["mins"]))
        marker = tr("today.flow_marker") if row["flow"] else ""
        lines.append(
            f"  {status} {begin.strftime('%H:%M')}-{end.strftime('%H:%M')}  "
            f"{fmt_minutes(float(row['mins']))}{marker}{suffix}"
        )
    return "\n".join(lines)
