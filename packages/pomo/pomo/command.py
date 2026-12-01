"""Pick a past session and turn it into a runnable command.

``pomo -c`` lists the sessions of the last ``command_days`` calendar days;
``pomo -l <range>,p`` does the same over the range given to ``-l`` and matches
the fuzzy query against tag and mark only.  The selected row is turned into a
command such as ``pomo 25 -t dev -m 'ai-search cli'`` that starts the same
session again; the user edits it before running it.

A standalone program cannot write into the parent shell's input buffer, so
``pomo`` only prints the command.  The zsh wrapper documented in the README
intercepts ``pomo -c`` and ``pomo -l <range>,p`` and puts that output on the
command line (``print -z``).
"""

from __future__ import annotations

import shlex
import shutil
import sqlite3
import subprocess
from datetime import datetime, timedelta
from typing import Callable, List, Optional, Sequence

from . import db
from .duration import fmt_minutes
from .i18n import tr

FZF_HEIGHT = "40%"

Runner = Callable[[Sequence[str]], Optional[str]]


class FzfMissing(RuntimeError):
    """fzf is not installed (or not on PATH)."""


class NoRecords(RuntimeError):
    """There is nothing to pick inside the configured window."""


def _single_line(value: object) -> str:
    """Replace line breaks so a tag/mark can never split a command or a row."""
    return str(value).replace("\r", " ").replace("\n", " ")


def _one_line(value: object) -> str:
    """Collapse whitespace so one record always occupies one fzf line."""
    return " ".join(_single_line(value).replace("\t", " ").split())


def compose(mins: float, tag: Optional[str], mark: Optional[str]) -> str:
    """Return the shell-ready command that repeats a session."""
    minutes = float(mins)
    parts = ["pomo"]
    parts.append(f"{minutes:g}" if minutes > 0 else "-f")
    if tag:
        parts += ["-t", shlex.quote(_single_line(tag))]
    if mark:
        parts += ["-m", shlex.quote(_single_line(mark))]
    return " ".join(parts)


def _rows_since(conn: sqlite3.Connection, start: datetime) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM pomos WHERE at >= ? ORDER BY at DESC, rowid DESC",
        (db.iso(start),),
    ).fetchall()


def recent_rows(conn: sqlite3.Connection, days: int) -> List[sqlite3.Row]:
    """Sessions from the last ``days`` calendar days (used by ``pomo -c``)."""
    today = db.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return _rows_since(conn, today - timedelta(days=max(1, int(days)) - 1))


def lookup_rows(conn: sqlite3.Connection, days: float) -> List[sqlite3.Row]:
    """Sessions from a rolling ``days`` window (used by ``pomo -l ...,p``).

    This matches how ``pomo -l`` itself computes its range (``now - days``),
    so picking and the summary always look at the same records.
    """
    return _rows_since(conn, db.now() - timedelta(days=float(days)))


def _prefix(row: sqlite3.Row) -> str:
    """Time, length and outcome (everything before tag/mark)."""
    minutes = float(row["mins"])
    length = fmt_minutes(minutes) if minutes > 0 else tr("command.flow")
    status = "✓" if row["done"] else "…"
    started = db.parse_iso(row["at"]).strftime("%Y-%m-%d %H:%M")
    return f"{started}  {length:>5}  {status}"


def display(row: sqlite3.Row) -> str:
    """One human readable line: time, length, outcome, tag and mark."""
    extras = []
    if row["tag"]:
        extras.append(f"#{_one_line(row['tag'])}")
    if row["mark"]:
        extras.append(_one_line(row["mark"]))
    suffix = "  " + "  ".join(extras) if extras else ""
    return _prefix(row) + suffix


def _run_fzf(
    lines: Sequence[str],
    *,
    nth: Optional[str] = None,
    with_nth: str = "1",
    header: Optional[str] = None,
) -> Optional[str]:
    binary = shutil.which("fzf")
    if binary is None:
        raise FzfMissing(tr("command.fzf_missing"))
    args = [
        binary,
        "--height=" + FZF_HEIGHT,
        "--reverse",
        "--no-multi",
        "--delimiter=\t",
        "--with-nth=" + with_nth,
    ]
    if nth:
        args.append("--nth=" + nth)
    args += [
        "--header=" + (header or tr("command.header")),
        "--prompt=pomo > ",
    ]
    try:
        proc = subprocess.run(
            args,
            input="\n".join(lines) + "\n",
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        raise FzfMissing(tr("command.fzf_missing")) from exc
    if proc.returncode != 0:
        return None
    return proc.stdout.strip("\n") or None


def _run_fzf_tag_mark(lines: Sequence[str]) -> Optional[str]:
    # Fields: 1 = time/length/status, 2 = tag, 3 = mark, 4 = hidden id.
    # Display 1-3 and restrict matching to 2-3.
    return _run_fzf(
        lines,
        nth="2,3",
        with_nth="1,2,3",
        header=tr("command.header_pick"),
    )


def choose(
    rows: Sequence[sqlite3.Row],
    days: float,
    runner: Optional[Runner] = None,
    *,
    match_tag_mark: bool = False,
) -> Optional[str]:
    """Pick one row and return the command that repeats it.

    ``runner`` receives the fzf lines and returns the selected one (or None
    when cancelled); it is injectable so the picker is testable without a TTY.
    With ``match_tag_mark`` each line is ``display<TAB>tag<TAB>mark<TAB>id``
    and the default fzf runner only matches the tag/mark fields.
    """
    if not rows:
        raise NoRecords(tr("command.empty", days=days))

    if match_tag_mark:
        lines = [
            "{}\t{}\t{}\t{}".format(
                _prefix(row),
                _one_line(row["tag"] or ""),
                _one_line(row["mark"] or ""),
                row["id"],
            )
            for row in rows
        ]
    else:
        lines = [f"{display(row)}\t{row['id']}" for row in rows]

    if runner is None:
        runner = _run_fzf_tag_mark if match_tag_mark else _run_fzf
    selected = runner(lines)
    if not selected:
        return None

    pomo_id = selected.rsplit("\t", 1)[-1]
    row = next((candidate for candidate in rows if candidate["id"] == pomo_id), None)
    if row is None:
        return None
    return compose(float(row["mins"]), row["tag"], row["mark"])
