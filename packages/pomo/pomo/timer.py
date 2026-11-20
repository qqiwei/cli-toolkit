"""Background runner: sleeps until a pomo is due, or waits until a flow stops."""

from __future__ import annotations

import sys
import time
from datetime import timedelta

from . import db, notify
from .duration import fmt_minutes
from .i18n import tr

POLL_SECONDS = 5.0


def log(message: str) -> None:
    stamp = db.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp}] {message}", file=sys.stderr, flush=True)


def sleep_until(target) -> None:
    """Sleep in short chunks so clock jumps / suspend are picked up."""
    while True:
        remaining = (target - db.now()).total_seconds()
        if remaining <= 0:
            return
        time.sleep(min(remaining, POLL_SECONDS))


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
    row = db.get_pomo(conn, pomo_id)
    if row is None:
        log(tr("timer.missing", id=pomo_id))
        return 1

    if row["flow"]:
        log(tr("timer.flow_started", id=pomo_id))
        while True:
            time.sleep(POLL_SECONDS)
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

    sleep_until(target)

    title, message = build_message(row)
    dismissed, backend, problems = notify.notify_and_wait(title, message)
    for problem in problems:
        log(tr("notify.unavailable", problem=problem))
    log(tr("notify.result", dismissed=dismissed, backend=backend))

    # The pomo really did run to its end; mark it done even if the desktop
    # notification could not be shown, otherwise the record would be lost.
    db.set_done(conn, pomo_id, True)
    if db.get_meta(conn, "running_id") == pomo_id:
        db.del_meta(conn, "running_id", "running_pid")
        conn.commit()
    log(tr("timer.marked", id=pomo_id))
    return 0
