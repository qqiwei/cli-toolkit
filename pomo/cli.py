"""Command line entry point for pomo."""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from typing import Optional, Tuple

from . import __version__, completion, db, i18n, session, stats
from .duration import DurationError, fmt_minutes, parse_duration
from .i18n import tr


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


def parse_lookup_spec(spec: str) -> Tuple[float, bool, bool]:
    """``"2,s"`` -> ``(14.0 days, True, False)``; ``"2,s,f"`` also lists unfinished ones.

    Tokens (comma separated, any order):
    ``2`` / ``2w`` / ``1m``  time range (default 1w), ``s`` group by state,
    ``f`` additionally show unfinished (``done = 0``) records.
    """
    days = 7.0
    by_state = False
    include_unfinished = False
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
        match = re.fullmatch(r"(\d+(?:\.\d+)?)([wm]?)", token)
        if not match:
            raise ValueError(tr("lookup.invalid", token=token))
        amount = float(match.group(1))
        unit = match.group(2) or "w"
        days = amount * (30.0 if unit == "m" else 7.0)
    if days <= 0:
        raise ValueError(tr("lookup.range"))
    return days, by_state, include_unfinished


def _state_line(state: str, changed) -> str:
    since = tr("state.since", at=changed.strftime("%Y-%m-%d %H:%M")) if changed else tr("state.default")
    return tr("state.line", state=state, label=i18n.state_label(state), since=since)


def cmd_status(conn: sqlite3.Connection) -> int:
    state, changed = stats.current_state(conn)
    print(_state_line(state, changed))
    print()

    running = session.get_running(conn)
    if running:
        print(session.format_running(running))
    else:
        print(tr("status.no_running"))
    print()
    print(session.format_today(conn))
    return 0


def cmd_start(conn: sqlite3.Connection, args) -> int:
    if args.flow:
        minutes = 0.0
    else:
        try:
            minutes = parse_duration(args.duration)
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
        print(session.format_running(exc.info), file=sys.stderr)
        return 1
    print(session.format_started(info))
    return 0


def confirm(question: str) -> bool:
    """Ask a yes/no question on the terminal; anything but yes means no."""
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:
        print()
        return False
    return answer.strip().lower() in {"y", "yes"}


def confirm_flow(question: str) -> str:
    """Ask how to end a flow: ``done``, ``skip`` or ``cancel``."""
    try:
        answer = input(f"{question} ").strip().lower()
    except EOFError:
        print()
        return "cancel"
    if answer in {"y", "yes", "是", "done", "完成"}:
        return "done"
    if answer in {"s", "skip", "跳过"}:
        return "skip"
    return "cancel"


def cmd_kill(conn: sqlite3.Connection) -> int:
    running = session.get_running(conn)
    if not running:
        print(tr("kill.none"))
        return 1

    print(session.format_running(running))
    is_flow = bool(running.get("flow"))
    try:
        if is_flow:
            choice = confirm_flow(tr("kill.flow_confirm"))
        else:
            choice = "done" if confirm(tr("kill.confirm")) else "cancel"
    except KeyboardInterrupt:
        print("\n" + tr("kill.cancelled"))
        return 130
    if choice == "cancel":
        print(tr("kill.cancelled"))
        return 0

    complete = choice != "skip"
    if is_flow:
        killed = session.kill(conn, complete=complete)
    else:
        killed = session.kill(conn)
    if not killed:
        print(tr("kill.none"))
        return 1

    if killed.get("flow"):
        key = "kill.flow_stopped" if complete else "kill.flow_skipped"
        print("■ " + tr(key, elapsed=killed.get("elapsed", 0.0)))
    else:
        print(
            "■ "
            + tr(
                "kill.terminated",
                mins=fmt_minutes(killed["mins"]),
                elapsed=killed["elapsed"],
            )
        )
    return 0


def cmd_lookup(conn: sqlite3.Connection, spec: str) -> int:
    try:
        days, by_state, include_unfinished = parse_lookup_spec(spec)
    except ValueError as exc:
        print(f"pomo: {exc}", file=sys.stderr)
        return 2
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
        print(session.format_running(running), file=sys.stderr)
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

    actions = [bool(args.kill), args.lookup is not None, args.state is not None]
    if sum(actions) > 1:
        parser.error(tr("error.exclusive"))
    if args.flow and any(actions):
        parser.error(tr("error.flow_with_actions"))
    if args.flow and args.duration is not None:
        parser.error(tr("error.flow_with_duration"))
    if any(actions) and args.duration is not None:
        parser.error(tr("error.duration_with_actions"))

    try:
        conn = db.connect()
    except sqlite3.Error as exc:
        print(tr("error.db_open", path=db.db_path(), error=exc), file=sys.stderr)
        return 1

    try:
        if args.kill:
            return cmd_kill(conn)
        if args.lookup is not None:
            return cmd_lookup(conn, args.lookup)
        if args.state is not None:
            return cmd_state(conn, args.state)
        if args.flow or args.duration is not None:
            return cmd_start(conn, args)
        return cmd_status(conn)
    except KeyboardInterrupt:
        print("\n" + tr("error.cancelled"), file=sys.stderr)
        return 130
    finally:
        conn.close()
