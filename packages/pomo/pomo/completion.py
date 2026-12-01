"""Shell completion helpers.

These are plain ``(prefix, parsed_args, **kwargs) -> list[str]`` functions, the
signature argcomplete expects.  They are attached to the argparse actions in
``cli.build_parser``; if argcomplete is not installed the attributes are simply
ignored and pomo behaves exactly as before.
"""

from __future__ import annotations

from typing import List

from . import db
from .stats import VALID_STATES

#: suggestions for ``-l`` (comma separated tokens)
LOOKUP_OPTIONS = (
    "1w",
    "2w",
    "4w",
    "8w",
    "1m",
    "3m",
    "6m",
    "s",
    "f",
    "2,s",
    "2,s,f",
    "4w,s,f",
)

#: suggestions for the positional duration
DURATION_OPTIONS = ("25", "5", "10", "15", "30", "45", "50", "60", "90m", "1.5h", "1h30m")


def _filtered(options, prefix: str) -> List[str]:
    return [option for option in options if option.startswith(prefix)]


def complete_state(prefix, parsed_args=None, **kwargs) -> List[str]:
    return _filtered(VALID_STATES, prefix)


def complete_duration(prefix, parsed_args=None, **kwargs) -> List[str]:
    # A flow has no duration, so do not suggest numbers after -f.
    if getattr(parsed_args, "flow", False):
        return []
    return _filtered(DURATION_OPTIONS, prefix)


def complete_lookup(prefix, parsed_args=None, **kwargs) -> List[str]:
    head, sep, tail = prefix.rpartition(",")
    if sep:
        used = {token.strip().lower() for token in head.split(",")}
        options = [option for option in ("s", "f") if option not in used]
        return [f"{head},{option}" for option in options if option.startswith(tail)]
    return _filtered(LOOKUP_OPTIONS, prefix)


def _query(sql: str, column: str) -> List[str]:
    try:
        conn = db.connect()
    except Exception:  # noqa: BLE001 - completion must never blow up
        return []
    try:
        return [row[column] for row in conn.execute(sql).fetchall() if row[column]]
    except Exception:  # noqa: BLE001 - old/partial databases
        return []
    finally:
        conn.close()


def complete_tag(prefix, parsed_args=None, **kwargs) -> List[str]:
    """Existing tags, so ``-t`` can be reused instead of retyped."""
    tags = _query(
        "SELECT DISTINCT tag FROM pomos WHERE tag IS NOT NULL AND tag <> '' ORDER BY tag",
        "tag",
    )
    return _filtered(tags, prefix)


def complete_mark(prefix, parsed_args=None, **kwargs) -> List[str]:
    """Recently used marks, newest first."""
    marks = _query(
        "SELECT mark FROM pomos WHERE mark IS NOT NULL AND mark <> '' "
        "GROUP BY mark ORDER BY MAX(at) DESC, mark LIMIT 20",
        "mark",
    )
    return _filtered(marks, prefix)
