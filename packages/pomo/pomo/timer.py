"""Background runner: sleeps until a pomo is due, or waits until an open session stops."""

from __future__ import annotations

import sys
import time
from datetime import timedelta

from . import config, db, notify
from .duration import fmt_minutes
from .i18n import tr

POLL_SECONDS = 5.0  # fallback; the live value is settings.poll_seconds


def log(message: str) -> None:
    stamp = db.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp}] {message}", file=sys.stderr, flush=True)


def sleep_until(target, poll: float = POLL_SECONDS) -> None:
    """Sleep in short chunks so clock jumps / suspend are picked up."""
    while True:
        remaining = (target - db.now()).total_seconds()
        if remaining <= 0:
            return
        time.sleep(min(remaining, poll))


def build_message(row) -> tuple:
    """Return ``(title, body)`` for the popup of a finished pomo."""
    started = db.parse_iso(row["at"])
    minutes = fmt_minutes(float(row["mins"]))
    extras = []
    if row["tag"]:
        extras.append(f"tag: {row['tag']}")
    if row["mark"]:
        extras.append(f"mark: {row['mark']}")
    detail = "  |  ".join(extras) if extras else tr("notify.no_meta")

    body = "\n".join(
        [
            tr("notify.head", mins=minutes),
            detail,
            tr("notify.started", at=started.strftime("%Y-%m-%d %H:%M:%S")),
            tr("notify.hint"),
        ]
    )
    return tr("notify.title", mins=minutes), body


def run(pomo_id: str) -> int:
    conn = db.connect()
    poll = config.get_float(conn, "poll_seconds")
    row = db.get_pomo(conn, pomo_id)
    if row is None:
        log(tr("timer.missing", id=pomo_id))
        return 1

    if float(row["mins"]) <= 0:
        log(tr("timer.flow_started", id=pomo_id))
        while True:
            time.sleep(poll)
            current = db.get_pomo(conn, pomo_id)
            if current is None or current["done"]:
                return 0

    started = db.parse_iso(row["at"])
    minutes = float(row["mins"])
    target = started + timedelta(minutes=minutes)
    log(
        tr(
            "timer.started",
            id=pomo_id,
            mins=fmt_minutes(minutes),
            end=db.iso(target),
        )
    )

    sleep_until(target, poll)

    current = db.get_pomo(conn, pomo_id)
    if current is not None:
        row = current
    title, message = build_message(row)
    choice, backend, problems = notify.notify_and_wait(title, message)
    for problem in problems:
        log(tr("notify.unavailable", problem=problem))
    log(tr("notify.result", choice=choice, backend=backend))

    # Count the whole wall-clock time from the start through the popup
    # dismissal, rounded to whole minutes.  Done counts it, Discard keeps the
    # record but excludes it from statistics.  No notifier also defaults to
    # done, so a finished pomo is never lost.
    done = choice != "discard"
    minutes = db.elapsed_minutes(db.parse_iso(row["at"]))
    db.finish_session(conn, pomo_id, minutes, done)
    if db.get_meta(conn, "running_id") == pomo_id:
        db.del_meta(conn, "running_id", "running_pid")
        conn.commit()
    log(tr("timer.recorded", id=pomo_id, done=done))
    return 0
