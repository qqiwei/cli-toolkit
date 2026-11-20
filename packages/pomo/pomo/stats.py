"""Statistics, the per-hour ``days`` buckets and the state machine."""

from __future__ import annotations

import sqlite3
from bisect import bisect_right
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from . import db
from .duration import fmt_minutes
from .i18n import display_width, pad, state_label, tr

INITIAL_STATE = "vacation"
VALID_STATES = ("workday", "weekend", "holiday", "vacation")
HISTOGRAM_MIN_DAYS = 14  # two weeks and more -> also show the days histogram

COLUMN_WIDTHS = {"count": 6, "total": 10, "average": 10, "share": 8}


# ------------------------------------------------------------------- states


def load_states(conn: sqlite3.Connection) -> List[Tuple[datetime, str]]:
    rows = conn.execute("SELECT at, state FROM states ORDER BY at").fetchall()
    return [(db.parse_iso(row["at"]), row["state"]) for row in rows]


def state_at(states: List[Tuple[datetime, str]], moment: datetime) -> str:
    if not states:
        return INITIAL_STATE
    keys = [at for at, _ in states]
    index = bisect_right(keys, moment) - 1
    return states[index][1] if index >= 0 else INITIAL_STATE


def current_state(conn: sqlite3.Connection) -> Tuple[str, Optional[datetime]]:
    states = load_states(conn)
    if not states:
        return INITIAL_STATE, None
    return states[-1][1], states[-1][0]


def set_state(conn: sqlite3.Connection, state: str) -> Tuple[str, str, Optional[datetime], bool]:
    """Switch to ``state``.

    Returns ``(previous, state, at, recorded)``.  Setting the state that is
    already active is a no-op: nothing is written to the database and
    ``recorded`` is False (``at`` is then the moment the current state began).
    """
    if state not in VALID_STATES:
        raise ValueError(tr("state.unknown", state=state, states=", ".join(VALID_STATES)))
    previous, since = current_state(conn)
    if previous == state:
        return previous, state, since, False

    stamp = db.now()
    # `at` is the primary key and has one-second resolution; two switches in
    # the same second must not collide, so walk forward until a slot is free.
    while conn.execute("SELECT 1 FROM states WHERE at = ?", (db.iso(stamp),)).fetchone():
        stamp += timedelta(seconds=1)
    conn.execute("INSERT INTO states(at, state) VALUES(?, ?)", (db.iso(stamp), state))
    conn.commit()
    return previous, state, stamp, True


def recent_states(conn: sqlite3.Connection, limit: int = 5) -> List[sqlite3.Row]:
    return conn.execute("SELECT at, state FROM states ORDER BY at DESC LIMIT ?", (limit,)).fetchall()


# --------------------------------------------------------------- days table


def split_minutes(start: datetime, minutes: float) -> Dict[Tuple[str, int], float]:
    """Distribute ``minutes`` linearly over the natural hours it covers."""
    buckets: Dict[Tuple[str, int], float] = {}
    remaining = float(minutes)
    cursor = start
    guard = 0
    while remaining > 1e-9 and guard < 10000:
        guard += 1
        hour_start = cursor.replace(minute=0, second=0, microsecond=0)
        hour_end = hour_start + timedelta(hours=1)
        available = (hour_end - cursor).total_seconds() / 60.0
        take = min(remaining, max(available, 0.0) or 60.0)
        key = (hour_start.date().isoformat(), hour_start.hour)
        buckets[key] = buckets.get(key, 0.0) + take
        remaining -= take
        cursor = cursor + timedelta(minutes=take)
    return buckets


def update_days(conn: sqlite3.Connection) -> int:
    """Fold completed sessions that are not in the days table yet.

    A per-row ``days_done`` flag is used instead of a chronological cursor:
    a flow can start before other pomos and finish much later, so completion
    order is not the same as start order.
    """
    rows = conn.execute(
        "SELECT id, at, mins FROM pomos WHERE done = 1 AND days_done = 0 "
        "ORDER BY at, id"
    ).fetchall()
    if not rows:
        return 0

    buckets: Dict[Tuple[str, int], float] = {}
    for row in rows:
        for key, minutes in split_minutes(db.parse_iso(row["at"]), float(row["mins"])).items():
            buckets[key] = buckets.get(key, 0.0) + minutes

    if buckets:
        db.add_day_minutes(conn, buckets)
    conn.executemany(
        "UPDATE pomos SET days_done = 1 WHERE id = ?",
        [(row["id"],) for row in rows],
    )
    conn.commit()
    return len(rows)


def day_rows(conn: sqlite3.Connection, first_day: date, last_day: date) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT day, hour, minutes FROM days WHERE day >= ? AND day <= ? ORDER BY day, hour",
        (first_day.isoformat(), last_day.isoformat()),
    ).fetchall()


# ------------------------------------------------------------------ lookup


def _share_bar(ratio: float, width: int = 18) -> str:
    filled = int(round(max(0.0, min(1.0, ratio)) * width))
    return "█" * filled + "·" * (width - filled)


def _summary_rows(conn: sqlite3.Connection, start: datetime, by_state: bool) -> List[Tuple[str, int, float]]:
    """Return ``[(key, count, minutes)]`` for the given window."""
    if not by_state:
        rows = conn.execute(
            "SELECT NULLIF(tag, '') AS key, COUNT(*) AS n, SUM(mins) AS total "
            "FROM pomos WHERE done = 1 AND at >= ? GROUP BY key ORDER BY total DESC",
            (db.iso(start),),
        ).fetchall()
        return [(r["key"] or tr("summary.no_tag"), r["n"], float(r["total"] or 0)) for r in rows]

    states = load_states(conn)
    buckets: Dict[str, List[float]] = {}
    rows = conn.execute(
        "SELECT at, mins FROM pomos WHERE done = 1 AND at >= ? ORDER BY at", (db.iso(start),)
    ).fetchall()
    for row in rows:
        key = state_at(states, db.parse_iso(row["at"]))
        entry = buckets.setdefault(key, [0, 0.0])
        entry[0] += 1
        entry[1] += float(row["mins"])
    return sorted(((key, int(value[0]), value[1]) for key, value in buckets.items()), key=lambda item: -item[2])


def _print_summary(rows: List[Tuple[str, int, float]], by_state: bool, period_days: float) -> None:
    if not rows:
        print(tr("summary.none", days=period_days))
        return

    label = "state" if by_state else "tag"
    total_minutes = sum(row[2] for row in rows)
    total_count = sum(row[1] for row in rows)

    width = max([display_width(label)] + [display_width(row[0]) for row in rows]) + 2
    header = (
        "  " + pad(label, width)
        + pad(tr("summary.col.count"), COLUMN_WIDTHS["count"], right=True)
        + pad(tr("summary.col.total"), COLUMN_WIDTHS["total"], right=True)
        + pad(tr("summary.col.average"), COLUMN_WIDTHS["average"], right=True)
        + pad(tr("summary.col.share"), COLUMN_WIDTHS["share"], right=True)
        + "  " + tr("summary.col.bar")
    )
    print(header)
    for key, count, minutes in rows:
        share = minutes / total_minutes if total_minutes else 0.0
        print(
            "  " + pad(key, width)
            + pad(str(count), COLUMN_WIDTHS["count"], right=True)
            + pad(fmt_minutes(minutes), COLUMN_WIDTHS["total"], right=True)
            + pad(fmt_minutes(minutes / count), COLUMN_WIDTHS["average"], right=True)
            + pad(f"{share * 100:.1f}%", COLUMN_WIDTHS["share"], right=True)
            + "  " + _share_bar(share)
        )
    print(
        "  " + pad(tr("summary.total"), width)
        + pad(str(total_count), COLUMN_WIDTHS["count"], right=True)
        + pad(fmt_minutes(total_minutes), COLUMN_WIDTHS["total"], right=True)
        + pad(
            fmt_minutes(total_minutes / total_count if total_count else 0),
            COLUMN_WIDTHS["average"],
            right=True,
        )
    )


def _print_histogram(conn: sqlite3.Connection, first_day: date, last_day: date, by_state: bool) -> None:
    rows = day_rows(conn, first_day, last_day)
    if not rows:
        print(tr("hist.none"))
        return

    states = load_states(conn)
    if not by_state:
        totals: Dict[int, float] = {}
        for row in rows:
            totals[row["hour"]] = totals.get(row["hour"], 0.0) + float(row["minutes"])
        peak = max(totals.values()) if totals else 0.0
        print(tr("hist.title.hour", first=first_day, last=last_day))
        for hour in range(24):
            minutes = totals.get(hour, 0.0)
            width = int(round(minutes / peak * 40)) if peak else 0
            print(f"    {hour:02d}:00  {'▇' * width or '·':<40} {fmt_minutes(minutes):>8}")
        return

    grouped: Dict[int, Dict[str, float]] = {}
    for row in rows:
        day = date.fromisoformat(row["day"])
        moment = datetime.combine(day, datetime.min.time()) + timedelta(hours=int(row["hour"]))
        state = state_at(states, moment)
        slot = grouped.setdefault(int(row["hour"]), {})
        slot[state] = slot.get(state, 0.0) + float(row["minutes"])

    peak = max((sum(slot.values()) for slot in grouped.values()), default=0.0)
    print(tr("hist.title.state", first=first_day, last=last_day))
    legend = "  ".join(
        state if state_label(state) == state else f"{state}={state_label(state)}"
        for state in VALID_STATES
    )
    print(f"    legend: {legend}")
    for hour in sorted(grouped):
        slot = grouped[hour]
        total = sum(slot.values())
        parts = []
        for state in sorted(slot, key=lambda name: -slot[name]):
            ratio = slot[state] / peak if peak else 0.0
            parts.append(f"{state} {'▇' * max(1, int(round(ratio * 30)))} {fmt_minutes(slot[state])}")
        print(f"    {hour:02d}:00  total {fmt_minutes(total):>8}  " + " | ".join(parts))


def unfinished_rows(conn: sqlite3.Connection, start: datetime) -> List[sqlite3.Row]:
    """Records that never got confirmed (``done = 0``) inside the window."""
    return conn.execute(
        "SELECT * FROM pomos WHERE done = 0 AND at >= ? ORDER BY at",
        (db.iso(start),),
    ).fetchall()


def _print_unfinished(conn: sqlite3.Connection, start: datetime) -> None:
    rows = unfinished_rows(conn, start)
    if not rows:
        print(tr("unfinished.title"))
        print(tr("unfinished.none"))
        return

    running_id = db.get_meta(conn, "running_id")
    fixed = [row for row in rows if not row["flow"]]
    flow_count = len(rows) - len(fixed)
    total = sum(float(row["mins"]) for row in fixed)
    if fixed:
        key = "unfinished.summary_one" if len(rows) == 1 else "unfinished.summary"
        summary = tr(key, n=len(rows), mins=fmt_minutes(total))
        if flow_count:
            summary += tr("unfinished.flows_note", n=flow_count)
    else:
        key = (
            "unfinished.flows_summary_one"
            if len(rows) == 1
            else "unfinished.flows_summary"
        )
        summary = tr(key, n=len(rows))
    print(summary)

    for row in rows:
        begin = db.parse_iso(row["at"])
        extras = []
        if row["tag"]:
            extras.append(f"#{row['tag']}")
        if row["mark"]:
            extras.append(str(row["mark"]))
        suffix = "  " + "  ".join(extras) if extras else ""

        if row["flow"]:
            if row["id"] == running_id:
                elapsed = max(0.0, (db.now() - begin).total_seconds() / 60.0)
                status = tr("unfinished.flow_in_progress", elapsed=elapsed)
                end_text = "..."
            elif float(row["mins"]) > 0:
                planned = begin + timedelta(minutes=float(row["mins"]))
                end_text = planned.strftime("%H:%M")
                status = tr(
                    "unfinished.flow_skipped",
                    elapsed=float(row["mins"]),
                )
            else:
                status = tr("unfinished.flow_not_stopped")
                end_text = "?"
            print(
                f"  … {begin.strftime('%H:%M')}-{end_text}  "
                f"{tr('unfinished.flow_label')}{suffix}  [{status}]"
            )
            continue

        planned = begin + timedelta(minutes=float(row["mins"]))
        if row["id"] == running_id:
            elapsed = min((db.now() - begin).total_seconds() / 60.0, float(row["mins"]))
            status = tr(
                "unfinished.in_progress",
                elapsed=elapsed,
                target=fmt_minutes(float(row["mins"])),
            )
        else:
            status = tr("unfinished.not_completed")
        print(
            f"  … {begin.strftime('%H:%M')}-{planned.strftime('%H:%M')}  "
            f"{fmt_minutes(float(row['mins']))}{suffix}  [{status}]"
        )


def print_lookup(
    conn: sqlite3.Connection,
    period_days: float,
    by_state: bool = False,
    include_unfinished: bool = False,
) -> None:
    """Entry point for ``pomo -l``."""
    covered = update_days(conn)

    end = db.now()
    start = end - timedelta(days=period_days)
    print(
        tr(
            "lookup.title",
            days=period_days,
            start=start.strftime("%Y-%m-%d %H:%M"),
            end=end.strftime("%Y-%m-%d %H:%M"),
        )
    )
    if covered:
        print(tr("lookup.covered", n=covered))
    print(tr("lookup.by", kind="state" if by_state else "tag"))
    _print_summary(_summary_rows(conn, start, by_state), by_state, period_days)

    if include_unfinished:
        print()
        _print_unfinished(conn, start)

    if period_days >= HISTOGRAM_MIN_DAYS:
        print()
        _print_histogram(conn, start.date(), end.date(), by_state)
