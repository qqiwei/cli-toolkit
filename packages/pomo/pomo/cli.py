"""Command line entry point for pomo."""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from typing import Optional, Tuple

from . import __version__, command, completion, config, db, i18n, session, stats
from .duration import DurationError, parse_duration
from .i18n import tr

STATUS_RULE = "─" * 60


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pomo",
        description=tr("app.description"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=tr("app.epilog"),
    )
    parser.add_argument(
        "duration",
        nargs="?",
        help=tr("help.duration"),
    ).completer = completion.complete_duration
    parser.add_argument("-m", "--mark", help=tr("help.mark")).completer = completion.complete_mark
    parser.add_argument("-t", "--tag", help=tr("help.tag")).completer = completion.complete_tag
    parser.add_argument("-f", "--flow", action="store_true", help=tr("help.flow"))
    parser.add_argument("-k", "--kill", action="store_true", help=tr("help.kill"))
    parser.add_argument("-c", "--command", action="store_true", help=tr("help.command"))
    parser.add_argument(
        "-l",
        "--lookup",
        nargs="?",
        const="",
        metavar="SPEC",
        help=tr("help.lookup"),
    ).completer = completion.complete_lookup
    parser.add_argument(
        "-s",
        "--state",
        nargs="?",
        const="",
        metavar="STATE",
        help=tr("help.state"),
    ).completer = completion.complete_state
    parser.add_argument("--lang", choices=i18n.LANGUAGES, help=tr("help.lang"))
    parser.add_argument("-V", "--version", action="version", version=f"pomo {__version__}")
    parser.add_argument("--db-path", action="store_true", help=tr("help.db_path"))
    return parser


def parse_lookup_spec(
    spec: str, default_days: float = 7.0
) -> Tuple[float, bool, bool, bool]:
    """Parse ``-l`` tokens into ``(days, by_state, include_unfinished, pick)``.

    ``"2,s"`` -> two weeks, grouped by state; ``"2,s,f"`` also lists
    not-counted records; ``"2,p"`` picks one record from the last two weeks
    with fzf.  Tokens (comma separated, any order):
    ``2`` / ``2w`` / ``1m``  time range (default ``default_days``),
    ``s`` group by state, ``f`` also show not-counted (``done = 0``) records,
    ``p`` pick with fzf (searches tag/mark; ``s`` and ``f`` have no effect).
    """
    days = default_days
    by_state = False
    include_unfinished = False
    pick = False
    for token in (spec or "").split(","):
        token = token.strip().lower()
        if not token:
            continue
        if token in ("s", "state"):
            by_state = True
            continue
        if token in ("f", "unfinished"):
            include_unfinished = True
            continue
        if token in ("p", "pick"):
            pick = True
            continue
        match = re.fullmatch(r"(\d+(?:\.\d+)?)([wm]?)", token)
        if not match:
            raise ValueError(tr("lookup.invalid", token=token))
        amount = float(match.group(1))
        unit = match.group(2) or "w"
        days = amount * (30.0 if unit == "m" else 7.0)
    if days <= 0:
        raise ValueError(tr("lookup.range"))
    return days, by_state, include_unfinished, pick


def _state_line(state: str, changed) -> str:
    since = tr("state.since", at=changed.strftime("%Y-%m-%d %H:%M")) if changed else tr("state.default")
    return tr("state.line", state=state, label=i18n.state_label(state), since=since)


def _running_text(conn: sqlite3.Connection, info: dict) -> str:
    """Render a running session with the widths configured in settings."""
    return session.format_running(
        info,
        label_width=config.get_int(conn, "label_width"),
        progress_width=config.get_int(conn, "progress_bar_width"),
    )


def cmd_status(conn: sqlite3.Connection) -> int:
    state, changed = stats.current_state(conn)
    print(_state_line(state, changed))
    print()

    running = session.get_running(conn)
    if running:
        print(_running_text(conn, running))
    else:
        print(tr("status.no_running"))
    print(STATUS_RULE)
    print(session.format_recent(conn, config.get_int(conn, "status_days")))
    return 0


def cmd_update(conn: sqlite3.Connection, args) -> int:
    """Update tag/mark on the running session (no duration given)."""
    running = session.get_running(conn)
    if not running:
        print(tr("update.none"), file=sys.stderr)
        return 1

    tag_set = args.tag is not None
    mark_set = args.mark is not None
    db.update_session_meta(
        conn,
        running["id"],
        tag=args.tag if tag_set else db.UNSET,
        mark=args.mark if mark_set else db.UNSET,
    )
    if tag_set:
        running["tag"] = args.tag or None
    if mark_set:
        running["mark"] = args.mark or None

    print(tr("update.done"))
    print(_running_text(conn, running))
    return 0


def cmd_start(conn: sqlite3.Connection, args) -> int:
    if args.flow:
        minutes = 0.0
    else:
        try:
            minutes = parse_duration(
                args.duration,
                max_minutes=config.get_float(conn, "max_duration_minutes"),
            )
        except DurationError as exc:
            print(f"pomo: {exc}", file=sys.stderr)
            return 2

    try:
        info = session.start(
            conn,
            minutes,
            tag=args.tag,
            mark=args.mark,
            flow=args.flow,
        )
    except session.AlreadyRunning as exc:
        print(tr("start.duplicate"), file=sys.stderr)
        print(_running_text(conn, exc.info), file=sys.stderr)
        return 1
    print(session.format_started(info, config.get_int(conn, "label_width")))
    return 0


def confirm_end(question: str) -> str:
    """Ask how to end a session: ``done``, ``discard`` or ``cancel``.

    An empty answer (or anything unrecognised) keeps the session running.
    """
    try:
        answer = input(f"{question} ").strip().lower()
    except EOFError:
        print()
        return "cancel"
    if answer in {"y", "yes", "done", "是", "完成"}:
        return "done"
    if answer in {"n", "no", "discard", "skip", "s", "放弃", "跳过"}:
        return "discard"
    return "cancel"


def cmd_kill(conn: sqlite3.Connection) -> int:
    running = session.get_running(conn)
    if not running:
        print(tr("kill.none"))
        return 1

    print(_running_text(conn, running))
    try:
        choice = confirm_end(tr("kill.confirm"))
    except KeyboardInterrupt:
        print("\n" + tr("kill.cancelled"))
        return 130
    if choice == "cancel":
        print(tr("kill.cancelled"))
        return 0

    done = choice == "done"
    killed = session.kill(conn, done=done)
    if not killed:
        print(tr("kill.none"))
        return 1

    if done:
        print("■ " + tr("kill.done", elapsed=killed.get("elapsed", 0.0)))
    else:
        print("■ " + tr("kill.discarded", elapsed=killed.get("elapsed", 0.0)))
    return 0


def _print_picked(rows, days: float, *, match_tag_mark: bool = False) -> int:
    """Pick one row and print the command that repeats it."""
    try:
        picked = command.choose(rows, days, match_tag_mark=match_tag_mark)
    except (command.FzfMissing, command.NoRecords) as exc:
        print(f"pomo: {exc}", file=sys.stderr)
        return 1
    if picked:
        print(picked)
    return 0


def cmd_command(conn: sqlite3.Connection) -> int:
    """``pomo -c``: pick from the last ``command_days`` calendar days."""
    days = config.get_int(conn, "command_days")
    return _print_picked(command.recent_rows(conn, days), days)


def cmd_lookup(conn: sqlite3.Connection, spec: str) -> int:
    try:
        days, by_state, include_unfinished, pick = parse_lookup_spec(
            spec, default_days=config.get_float(conn, "lookup_days")
        )
    except ValueError as exc:
        print(f"pomo: {exc}", file=sys.stderr)
        return 2
    if pick:
        return _print_picked(
            command.lookup_rows(conn, days), days, match_tag_mark=True
        )
    stats.print_lookup(conn, days, by_state=by_state, include_unfinished=include_unfinished)
    return 0


def cmd_state(conn: sqlite3.Connection, value: str) -> int:
    if value == "":
        state, changed = stats.current_state(conn)
        print(_state_line(state, changed))
        history = stats.recent_states(conn)
        if history:
            print(tr("state.history"))
            for row in history:
                print(
                    f"  {row['at'].replace('T', ' ')}  ->  "
                    + i18n.state_with_label(row["state"])
                )
        else:
            print(tr("state.history.none"))
        return 0

    running = session.get_running(conn)
    if running:
        print(tr("state.blocked"), file=sys.stderr)
        print(_running_text(conn, running), file=sys.stderr)
        return 1

    try:
        previous, state, stamp, recorded = stats.set_state(conn, value)
    except ValueError as exc:
        print(f"pomo: {exc}", file=sys.stderr)
        return 2

    if not recorded:
        since = (
            tr("state.since", at=stamp.strftime("%Y-%m-%d %H:%M")) if stamp else tr("state.default")
        )
        print(
            tr(
                "state.unchanged",
                state=state,
                label=i18n.state_label(state),
                since=since,
            )
        )
    else:
        print(
            tr(
                "state.switched",
                previous=previous,
                state=state,
                at=stamp.strftime("%Y-%m-%d %H:%M"),
            )
        )
    return 0


def _enable_completion(parser: argparse.ArgumentParser) -> None:
    """Hook argcomplete into the parser when it is importable.

    Completion is best effort: if argcomplete cannot be imported, every
    command still works, so it is imported here (never at module import time).
    """
    try:
        import argcomplete
    except ImportError:
        return
    argcomplete.autocomplete(parser)


def main(argv: Optional[list] = None) -> int:
    from_shell = argv is None
    argv = list(sys.argv[1:] if from_shell else argv)

    # hidden entry point used by the detached background timer
    if argv and argv[0] == "_run":
        from .timer import run as run_timer

        i18n.set_lang(os.environ.get("POMO_LANG", i18n.DEFAULT_LANG))
        return run_timer(argv[1]) if len(argv) > 1 else 2

    # --lang must be known before argparse renders --help
    i18n.set_lang(i18n.detect_lang(argv))
    parser = build_parser()
    if from_shell:
        _enable_completion(parser)
    args = parser.parse_args(argv)

    if args.lang:
        i18n.set_lang(args.lang)

    if args.db_path:
        print(db.db_path())
        return 0

    actions = [
        bool(args.kill),
        bool(args.command),
        args.lookup is not None,
        args.state is not None,
    ]
    if sum(actions) > 1:
        parser.error(tr("error.exclusive"))
    if args.flow and any(actions):
        parser.error(tr("error.flow_with_actions"))
    if args.flow and args.duration is not None:
        parser.error(tr("error.flow_with_duration"))
    if any(actions) and args.duration is not None:
        parser.error(tr("error.duration_with_actions"))
    if any(actions) and (args.tag is not None or args.mark is not None):
        parser.error(tr("error.meta_with_actions"))

    try:
        conn = db.connect()
    except sqlite3.Error as exc:
        print(tr("error.db_open", path=db.db_path(), error=exc), file=sys.stderr)
        return 1

    try:
        if args.kill:
            return cmd_kill(conn)
        if args.command:
            return cmd_command(conn)
        if args.lookup is not None:
            return cmd_lookup(conn, args.lookup)
        if args.state is not None:
            return cmd_state(conn, args.state)
        if args.flow or args.duration is not None:
            return cmd_start(conn, args)
        if args.tag is not None or args.mark is not None:
            return cmd_update(conn, args)
        return cmd_status(conn)
    except KeyboardInterrupt:
        print("\n" + tr("error.cancelled"), file=sys.stderr)
        return 130
    finally:
        conn.close()
