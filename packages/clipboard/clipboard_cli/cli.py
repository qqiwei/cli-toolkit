"""clipboard - an fzf-powered clipboard history.

Usage:
    clipboard [TEXT...]   add TEXT (joined with spaces) and copy it
    clipboard             capture the current clipboard, pick history, copy
    clipboard -c [on|off|state] capture once, or control/inspect the watcher
    clipboard -l          list history, newest first (clipboard -l PATTERN filters)
    clipboard -d          delete repeatedly; clipboard -d PATTERN deletes matches
    clipboard -e          edit repeatedly; clipboard -e OLD NEW replaces everywhere
    clipboard -p          print the history path (clipboard -p PATH moves it)
    clipboard -L          print the limits (default: 200 entries)
    clipboard -L LIMIT    keep at most LIMIT entries, or ROWS,COLS, rNUM, cNUM
    clipboard -v          print the version

Entries may be multi-line; JSON Lines storage keeps the exact text.  fzf and
the clipboard tools are optional; without them the tool still lists and edits,
and falls back to a numbered picker / printing the selected text.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Tuple

from . import __version__, picker

APP_NAME = "clipboard"
DEFAULT_PROMPT = "clipboard> "
DEFAULT_LIMIT = 200
DEFAULT_COLUMNS = 0  # no line-width limit
EDIT_PROMPT = "edit> "
FZF_ENV = "CLIPBOARD_FZF"
WATCH_HELPER = Path(__file__).with_name("watch.py")


# --------------------------------------------------------------------- storage


def _data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / APP_NAME


def config_path() -> Path:
    """Where the custom history path is stored after ``clipboard -p PATH``."""
    return _data_dir() / "path"


def limit_path() -> Path:
    """Where the row/column limits are stored after ``clipboard -L LIMIT``."""
    return _data_dir() / "limit"


def read_limits() -> Tuple[int, int]:
    """Configured (rows, columns); columns 0 means no line-width limit."""
    try:
        raw = limit_path().read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        return DEFAULT_LIMIT, DEFAULT_COLUMNS
    values: List[int] = []
    for token in raw.split():
        try:
            values.append(int(token))
        except ValueError:
            break
    rows = values[0] if values and values[0] > 0 else DEFAULT_LIMIT
    columns = (
        values[1] if len(values) > 1 and values[1] > 0 else DEFAULT_COLUMNS
    )
    return rows, columns


def write_limits(rows: int, columns: int) -> None:
    """Atomically store the limits, mode 0600."""
    path = limit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    text = str(rows) if not columns else "{} {}".format(rows, columns)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text + "\n")
    os.replace(str(tmp), str(path))


def format_limits(rows: int, columns: int) -> str:
    """Canonical ``-L`` value: ``ROWS`` or ``ROWS,COLS``."""
    return str(rows) if not columns else "{},{}".format(rows, columns)


def parse_limits(requested: str) -> Optional[Tuple[Optional[int], Optional[int]]]:
    """Parse a ``-L`` value into (rows, columns); ``None`` means invalid.

    ``200`` fills the free slots rows first, so ``200,198`` is rows then
    columns; ``r200`` and ``c198`` name one limit explicitly and may come in
    any order (``c198,r200``).  An omitted limit keeps its stored value.
    """
    rows: Optional[int] = None
    columns: Optional[int] = None
    for part in requested.split(","):
        part = part.strip()
        if not part:
            return None
        key = part[0].lower()
        digits = part
        if key in ("r", "c"):
            digits = part[1:]
        else:
            key = ""
        try:
            value = int(digits)
        except ValueError:
            return None
        if value <= 0:
            return None
        if not key:
            key = "r" if rows is None else "c"
        if key == "r":
            if rows is not None:
                return None
            rows = value
        elif key == "c":
            if columns is not None:
                return None
            columns = value
    return rows, columns


def fits_columns(text: str, columns: Optional[int] = None) -> bool:
    """True when no line of ``text`` is wider than the column limit."""
    if columns is None:
        columns = read_limits()[1]
    if columns <= 0:
        return True
    return all(len(line) <= columns for line in text.splitlines())


def _not_recorded(text: str) -> str:
    """Explain why ``text`` was left out of the history."""
    columns = read_limits()[1]
    longest = max((len(line) for line in text.splitlines()), default=0)
    return (
        "clipboard: longest line is {} character(s), the limit is {}; "
        "not recorded".format(longest, columns)
    )


def data_path() -> Path:
    """Path of the history file (CLIPBOARD_FILE wins, then the saved path)."""
    env = os.environ.get("CLIPBOARD_FILE")
    if env:
        return Path(env).expanduser()
    try:
        stored = config_path().read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        stored = ""
    if stored:
        return Path(stored).expanduser()
    return _data_dir() / "history.jsonl"


def read_entries(path: Path) -> List[str]:
    """Read JSON Lines entries; malformed lines are ignored."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    entries: List[str] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, str):
            entries.append(value)
    return entries


def write_entries(path: Path, entries: List[str]) -> None:
    """Atomically replace the history, one JSON string per line, mode 0600."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        for entry in entries:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    os.replace(str(tmp), str(path))


def add_entry(
    path: Path,
    text: str,
    limit: Optional[int] = None,
    columns: Optional[int] = None,
) -> List[str]:
    """Add text, moving an exact duplicate to the newest position.

    Text that does not fit the column limit is left out of the history; callers
    that report to the user check ``fits_columns`` first.
    """
    entries = read_entries(path)
    if not text.strip():
        return entries
    if limit is None or columns is None:
        stored_rows, stored_columns = read_limits()
        limit = stored_rows if limit is None else limit
        columns = stored_columns if columns is None else columns
    if not fits_columns(text, columns):
        return entries
    entries = [old for old in entries if old != text]
    entries.append(text)
    if limit > 0 and len(entries) > limit:
        entries = entries[-limit:]
    write_entries(path, entries)
    return entries


def display_text(text: str) -> str:
    """One-line, injective representation used by fzf and ``-l``."""
    return (
        text.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def decode_display(display: str) -> str:
    mapping = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}
    out: List[str] = []
    i = 0
    while i < len(display):
        char = display[i]
        if char == "\\" and i + 1 < len(display):
            next_char = display[i + 1]
            if next_char in mapping:
                out.append(mapping[next_char])
                i += 2
                continue
        out.append(char)
        i += 1
    return "".join(out)


def _write_path_config(target: Path) -> None:
    cfg = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    tmp = cfg.with_name(cfg.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(str(target) + "\n")
    os.replace(str(tmp), str(cfg))


def _confirm_overwrite(target: Path) -> bool:
    print(
        f"clipboard: {target} is older; overwrite? [y/N] ",
        file=sys.stderr,
        end="",
        flush=True,
    )
    answer = sys.stdin.readline()
    return answer.strip().lower() in ("y", "yes")


def set_data_path(current: Path, requested: str) -> int:
    """Copy the current history to ``requested`` and make it the saved path."""
    if os.environ.get("CLIPBOARD_FILE"):
        print(
            "clipboard: CLIPBOARD_FILE is set; unset it before changing the path",
            file=sys.stderr,
        )
        return 1
    target = Path(requested).expanduser()
    if not target.is_absolute():
        target = Path.cwd() / target
    target = target.resolve()
    current = current.expanduser().resolve()
    if target == current:
        print(target)
        return 0
    if target.is_dir():
        print(f"clipboard: destination is a directory: {target}", file=sys.stderr)
        return 1

    if current.exists():
        if target.exists():
            src_mtime = current.stat().st_mtime_ns
            dst_mtime = target.stat().st_mtime_ns
            if dst_mtime > src_mtime:
                print(
                    f"clipboard: not overwritten: {target} is newer than {current}",
                    file=sys.stderr,
                )
                return 1
            if not _confirm_overwrite(target):
                print("clipboard: not changed", file=sys.stderr)
                return 0
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(current, target)
        os.chmod(target, 0o600)
    elif not target.exists():
        write_entries(target, [])

    _write_path_config(target)
    print(target)
    return 0


def set_limit(history: Path, requested: str) -> int:
    """Store the new limits; a row limit also trims the history."""
    parsed = parse_limits(requested)
    if parsed is None:
        print(
            "clipboard: --limit needs a positive number, ROWS,COLS, "
            "rNUM or cNUM",
            file=sys.stderr,
        )
        return 2
    new_rows, new_columns = parsed
    rows, columns = read_limits()
    if new_rows is not None:
        rows = new_rows
        entries = read_entries(history)
        if len(entries) > rows:
            write_entries(history, entries[-rows:])
    if new_columns is not None:
        columns = new_columns
    write_limits(rows, columns)
    print(format_limits(rows, columns))
    return 0


# ------------------------------------------------------------------- watcher


def watch_pid_path() -> Path:
    return _data_dir() / "watch.pid"


def _read_pid() -> Optional[int]:
    try:
        value = watch_pid_path().read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _remove_pid_file(pid: Optional[int] = None) -> None:
    path = watch_pid_path()
    if pid is not None:
        try:
            current = int(path.read_text(encoding="utf-8").strip())
        except (FileNotFoundError, ValueError):
            return
        if current != pid:
            return
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def start_watcher() -> int:
    pid = _read_pid()
    if pid is not None and _pid_running(pid):
        print(f"clipboard: watcher already running (pid {pid})", file=sys.stderr)
        return 0
    _remove_pid_file()
    try:
        proc = subprocess.Popen(
            [sys.executable, str(WATCH_HELPER)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=os.environ.copy(),
        )
    except OSError as exc:
        print(f"clipboard: cannot start watcher: {exc}", file=sys.stderr)
        return 1
    path = watch_pid_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(str(proc.pid) + "\n")
    os.replace(str(tmp), str(path))
    print(f"clipboard: watcher started (pid {proc.pid})", file=sys.stderr)
    return 0


def stop_watcher() -> int:
    pid = _read_pid()
    if pid is None or not _pid_running(pid):
        _remove_pid_file()
        print("clipboard: watcher is not running", file=sys.stderr)
        return 0
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        _remove_pid_file(pid)
        print("clipboard: watcher is not running", file=sys.stderr)
        return 0
    except OSError as exc:
        print(f"clipboard: cannot stop watcher: {exc}", file=sys.stderr)
        return 1
    for _ in range(20):
        if not _pid_running(pid):
            break
        time.sleep(0.05)
    if _pid_running(pid):
        try:
            os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
        except OSError:
            pass
    _remove_pid_file(pid)
    print(f"clipboard: watcher stopped (pid {pid})", file=sys.stderr)
    return 0


def watcher_state() -> int:
    pid = _read_pid()
    if pid is not None and _pid_running(pid):
        print(f"clipboard: watcher is running (pid {pid})")
        return 0
    _remove_pid_file()
    print("clipboard: watcher is stopped")
    return 0


# ------------------------------------------------------------------ clipboard


def _env_command(name: str) -> Optional[List[str]]:
    value = os.environ.get(name)
    return shlex.split(value) if value else None


def copy_candidates() -> List[List[str]]:
    override = _env_command("CLIPBOARD_COPY")
    if override:
        return [override]
    if sys.platform == "darwin":
        return [["pbcopy"]]
    if os.name == "nt":
        return [["clip"]]
    candidates: List[List[str]] = []
    if os.environ.get("WAYLAND_DISPLAY"):
        candidates.append(["wl-copy"])
    candidates += [
        ["xclip", "-selection", "clipboard"],
        ["xsel", "--clipboard", "--input"],
        ["wl-copy"],
    ]
    return candidates


def paste_candidates() -> List[List[str]]:
    override = _env_command("CLIPBOARD_PASTE")
    if override:
        return [override]
    if sys.platform == "darwin":
        return [["pbpaste"]]
    if os.name == "nt":
        return [
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
            ["pwsh", "-NoProfile", "-Command", "Get-Clipboard"],
        ]
    candidates: List[List[str]] = []
    if os.environ.get("WAYLAND_DISPLAY"):
        candidates.append(["wl-paste"])
    candidates += [
        ["xclip", "-selection", "clipboard", "-o"],
        ["xsel", "--clipboard", "--output"],
        ["wl-paste"],
    ]
    return candidates


def copy_to_clipboard(text: str) -> bool:
    for cmd in copy_candidates():
        if not shutil.which(cmd[0]):
            continue
        try:
            subprocess.run(
                cmd,
                input=text,
                text=True,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except (OSError, subprocess.CalledProcessError):
            continue
    return False


def read_clipboard() -> Optional[str]:
    for cmd in paste_candidates():
        if not shutil.which(cmd[0]):
            continue
        try:
            proc = subprocess.run(
                cmd,
                text=True,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.CalledProcessError):
            continue
        return proc.stdout
    return None


# ---------------------------------------------------------------------- picker


def pick_displays(
    displays: List[str],
    query: str = "",
    focus: Optional[str] = None,
    *,
    multi: bool = False,
    actions: bool = False,
) -> picker.Selection:
    """Run the shared picker over already-escaped display strings."""
    return picker.select(
        displays,
        fzf_var=FZF_ENV,
        prompt=os.environ.get("CLIPBOARD_PROMPT", DEFAULT_PROMPT),
        query=query,
        header=picker.PICK_HEADER if actions else None,
        multi=multi,
        actions=actions,
        focus=focus,
    )


def focus_after(displays: List[str], index: int) -> Optional[str]:
    """Row to highlight after the row at ``index`` was removed or changed."""
    if not displays:
        return None
    return displays[min(index, len(displays) - 1)]


def edit_entry(text: str) -> Optional[str]:
    """Edit one entry; multi-line entries use VISUAL/EDITOR."""
    if "\n" not in text and "\r" not in text:
        return picker.edit(text, fzf_var=FZF_ENV, prompt=EDIT_PROMPT)
    return editor_edit(text)


def editor_edit(text: str) -> Optional[str]:
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if not editor:
        print(
            "clipboard: set VISUAL or EDITOR to edit multi-line entries",
            file=sys.stderr,
        )
        return None
    fd, name = tempfile.mkstemp(prefix="clipboard-edit-", suffix=".txt")
    os.close(fd)
    temp = Path(name)
    try:
        temp.write_text(text, encoding="utf-8")
        try:
            subprocess.run(shlex.split(editor) + [str(temp)], check=False)
        except OSError as exc:
            print(f"clipboard: cannot run editor: {exc}", file=sys.stderr)
            return None
        updated = temp.read_text(encoding="utf-8")
        if updated.endswith("\n") and not text.endswith("\n"):
            updated = updated[:-1]
        return updated
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass


# ---------------------------------------------------------------- bulk editing


def delete_containing(path: Path, pattern: str) -> int:
    """Delete every entry that contains ``pattern`` as a literal substring."""
    if not pattern:
        print("clipboard: empty pattern", file=sys.stderr)
        return 2
    entries = read_entries(path)
    if not entries:
        return _no_entries()
    kept = [entry for entry in entries if pattern not in entry]
    removed = len(entries) - len(kept)
    if not removed:
        return 0
    write_entries(path, kept)
    _report_deleted(removed, kept)
    return 0


def replace_in_entries(path: Path, old: str, new: str) -> int:
    """Replace every literal occurrence of ``old`` with ``new`` in all entries."""
    if not old:
        print("clipboard: empty search text", file=sys.stderr)
        return 2
    entries = read_entries(path)
    if not entries:
        return _no_entries()
    changed = 0
    updated: List[str] = []
    for entry in entries:
        if old in entry:
            changed += 1
            entry = entry.replace(old, new)
        if not entry.strip():
            continue
        updated = [other for other in updated if other != entry]
        updated.append(entry)
    if updated == entries:
        return 0
    write_entries(path, updated)
    if sys.stderr.isatty():
        if updated:
            print(f"\u2713 replaced in {changed} entry(s)", file=sys.stderr)
        else:
            print(
                f"clipboard: replaced in {changed} entry(s); history is now empty",
                file=sys.stderr,
            )
    return 0


def replace_entry(entries: List[str], choice: str, text: str) -> List[str]:
    index = entries.index(choice)
    return [
        text if i == index else entry
        for i, entry in enumerate(entries)
        if i == index or entry != text
    ]


def delete_entries(path: Path) -> int:
    """Keep the picker open after each deletion; Esc ends it."""
    query = ""
    focus: Optional[str] = None
    deleted = 0
    while True:
        entries = read_entries(path)
        if not entries:
            if deleted:
                print(
                    f"clipboard: deleted {deleted} entry(s); history is now empty",
                    file=sys.stderr,
                )
                return 0
            return _no_entries()
        displays = [display_text(entry) for entry in reversed(entries)]
        result = pick_displays(displays, query, focus)
        query = result.query
        if not result.choices:
            return 130
        index = displays.index(result.choices[0])
        entry = decode_display(result.choices[0])
        entries.remove(entry)
        write_entries(path, entries)
        deleted += 1
        focus = focus_after([display_text(old) for old in reversed(entries)], index)


def edit_entries(path: Path) -> int:
    """Keep the picker open after each edit; Esc at the picker ends it."""
    query = ""
    focus: Optional[str] = None
    while True:
        entries = read_entries(path)
        if not entries:
            return _no_entries()
        displays = [display_text(entry) for entry in reversed(entries)]
        result = pick_displays(displays, query, focus)
        query = result.query
        if not result.choices:
            return 130
        entry = decode_display(result.choices[0])
        text = edit_entry(entry)
        if text is None:
            return 130
        if not text.strip():
            print("clipboard: empty entry", file=sys.stderr)
            return 2
        updated = replace_entry(entries, entry, text)
        if updated != entries:
            write_entries(path, updated)
            if sys.stderr.isatty():
                print(f"\u2713 updated  {display_text(text)}", file=sys.stderr)
        focus = display_text(text)


def pick_clipboard(path: Path) -> int:
    """Capture the current clipboard, then pick and copy from history."""
    current = read_clipboard()
    if current is not None and current.strip():
        if fits_columns(current):
            add_entry(path, current)
        else:
            print(_not_recorded(current), file=sys.stderr)

    query = ""
    focus: Optional[str] = None
    deleted = 0
    while True:
        entries = read_entries(path)
        if not entries:
            if deleted:
                print(
                    f"clipboard: deleted {deleted} entry(s); history is now empty",
                    file=sys.stderr,
                )
                return 0
            return _no_entries()
        displays = [display_text(entry) for entry in reversed(entries)]
        result = pick_displays(displays, query, focus, multi=True, actions=True)
        query = result.query
        action = result.action
        if action is not None:
            if action["action"] == "delete":
                targets = [
                    decode_display(choice) for choice in result.choices
                ] or [decode_display(action["item"])]
                first = result.choices[0] if result.choices else action["item"]
                index = displays.index(first) if first in displays else 0
                removed = 0
                for target in targets:
                    if target in entries:
                        entries.remove(target)
                        removed += 1
                if removed:
                    write_entries(path, entries)
                    deleted += removed
                # The row that took the deleted one's place keeps the cursor.
                focus = focus_after(
                    [display_text(entry) for entry in reversed(entries)], index
                )
                continue
            entry = decode_display(action["item"])
            if entry not in entries:
                focus = action["item"]
                continue
            text = edit_entry(entry)
            if text is None:
                focus = action["item"]
                continue
            if not text.strip():
                print("clipboard: empty entry", file=sys.stderr)
                focus = action["item"]
                continue
            updated = replace_entry(entries, entry, text)
            if updated != entries:
                write_entries(path, updated)
                if sys.stderr.isatty():
                    print(f"\u2713 updated  {display_text(text)}", file=sys.stderr)
            focus = display_text(text)
            continue
        if not result.choices:
            return 130
        text = "\n".join(decode_display(choice) for choice in result.choices)
        print(text)
        if not copy_to_clipboard(text):
            print(
                "clipboard: no clipboard writer found; printed instead",
                file=sys.stderr,
            )
        return 0


# ------------------------------------------------------------------------ cli


class _MarkHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Show ``-e`` as taking the pair ``OLD NEW``, not a variadic list."""

    def _format_args(self, action, default_metavar):
        if action.dest == "edit" and action.nargs == argparse.ZERO_OR_MORE:
            return "[OLD NEW]"
        return super()._format_args(action, default_metavar)


class _HelpAction(argparse.Action):
    """Print normal help, then show runtime dependency status."""

    def __init__(
        self,
        option_strings,
        dest=argparse.SUPPRESS,
        default=argparse.SUPPRESS,
        help=None,
    ):
        super().__init__(
            option_strings, dest, nargs=0, default=default, help=help
        )

    def __call__(self, parser, namespace, values, option_string=None):
        parser.print_help()
        print()
        print("dependencies:")
        print(f"  python: {sys.version.split()[0]} (required: >=3.11)")
        try:
            import readline  # noqa: F401
        except ImportError:
            readline_status = "not available; plain input will be used"
        else:
            readline_status = "available"
        exe = picker.fzf_exe(FZF_ENV)
        found = shutil.which(exe)
        if found:
            try:
                proc = subprocess.run(
                    [exe, "--version"],
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                )
                version = proc.stdout.strip() or "unknown version"
            except (OSError, subprocess.SubprocessError):
                version = "version check failed"
            print(
                f"  fzf: {found} ({version}); "
                f"if no fzf, will try readline ({readline_status})"
            )
        else:
            print(
                "  fzf: not found (numbered picker; Ctrl-D/Ctrl-E/Ctrl-V unavailable); "
                f"will try readline ({readline_status})"
            )
        copy_tools = [cmd[0] for cmd in copy_candidates() if shutil.which(cmd[0])]
        paste_tools = [cmd[0] for cmd in paste_candidates() if shutil.which(cmd[0])]
        if copy_tools or paste_tools:
            print(
                "  clipboard: "
                f"copy={', '.join(copy_tools) or 'none'}; "
                f"paste={', '.join(paste_tools) or 'none'}"
            )
        else:
            print(
                "  clipboard: not found "
                "(copy prints text; capture needs a paste tool)"
            )
        editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
        if editor:
            print(f"  editor: {editor} (for multi-line edits)")
        else:
            print(
                "  editor: not set (VISUAL/EDITOR needed for multi-line edits)"
            )
        parser.exit(0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clipboard",
        usage=(
            "%(prog)s [-h] [-l [PATTERN]] [-d [PATTERN]] "
            "[-e [OLD NEW]] [-c [on|off|state]] [-p [PATH]] "
            "[-L [LIMIT]] [-v] [text ...]"
        ),
        description="An fzf-powered clipboard history for the command line.",
        formatter_class=_MarkHelpFormatter,
        add_help=False,
        epilog=(
            "examples:\n"
            "  clipboard            capture the clipboard, pick history, copy\n"
            "  clipboard hello      add hello and copy it\n"
            "  clipboard -c         capture the current clipboard\n"
            "  clipboard -c on      start the background watcher\n"
            "  clipboard -c off     stop the background watcher\n"
            "  clipboard -c state   show whether the watcher is running\n"
            "  clipboard -l todo    list entries containing todo\n"
            "  clipboard -d temp    delete all entries containing temp\n"
            "  clipboard -e a b     replace a with b in all entries\n"
            "  clipboard -p         print the history file path\n"
            "  clipboard -L         print the limits (default rows: 200)\n"
            "  clipboard -L 50      keep at most 50 entries\n"
            "  clipboard -L 50,198  also drop entries with a line over 198 chars\n"
            "  clipboard -L c198    only limit the line width (c=columns, r=rows)\n"
            "  clipboard -v         print the version"
        ),
    )
    parser.add_argument(
        "-h",
        "--help",
        action=_HelpAction,
        help="show this help plus dependency status",
    )
    parser.add_argument(
        "text",
        nargs="*",
        help="text to add and copy; omit it to pick from history",
    )
    parser.add_argument(
        "-c",
        "--capture",
        nargs="?",
        const=True,
        default=None,
        metavar="on|off|state",
        help="capture once; on/off/state control or inspect the watcher",
    )
    parser.add_argument(
        "-l",
        "--list",
        nargs="?",
        const=True,
        default=None,
        metavar="PATTERN",
        help="list entries, newest first; PATTERN filters by literal substring",
    )
    parser.add_argument(
        "-d",
        "--delete",
        nargs="?",
        const=True,
        default=None,
        metavar="PATTERN",
        help="delete repeatedly; PATTERN deletes all matching entries",
    )
    parser.add_argument(
        "-e",
        "--edit",
        nargs="*",
        default=None,
        metavar=("OLD", "NEW"),
        help="edit repeatedly; OLD NEW replaces in all entries",
    )
    parser.add_argument(
        "-p",
        "--path",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="print the history path; with PATH copy history there and save it",
    )
    parser.add_argument(
        "-L",
        "--limit",
        nargs="?",
        const="",
        default=None,
        metavar="LIMIT",
        help=(
            "keep at most LIMIT entries and, with cNUM, drop entries wider "
            "than NUM (default: 200 rows); NUM, ROWS,COLS, rNUM or cNUM; "
            "without LIMIT print them"
        ),
    )
    parser.add_argument(
        "-v", "--version", action="version", version="clipboard " + __version__
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    list_active = args.list is not None
    delete_active = args.delete is not None
    edit_active = args.edit is not None
    path_active = args.path is not None
    capture_active = args.capture is not None
    limit_active = args.limit is not None

    flags = [
        list_active,
        delete_active,
        edit_active,
        path_active,
        capture_active,
        limit_active,
    ]
    if sum(flags) > 1:
        parser.error(
            "use only one of: --list, --delete, --edit, --path, --capture, --limit"
        )
    if any(flags) and args.text:
        parser.error("flags cannot be combined with text to add")
    if args.capture not in (None, True, "on", "off", "state"):
        parser.error("clipboard -c takes on, off, or state")
    if list_active and isinstance(args.list, str) and not args.list:
        parser.error("clipboard -l PATTERN must not be empty")
    if delete_active and isinstance(args.delete, str) and not args.delete:
        parser.error("clipboard -d PATTERN must not be empty")
    if edit_active and args.edit and len(args.edit) != 2:
        parser.error("clipboard -e takes OLD and NEW, or no arguments to pick")
    if edit_active and args.edit and not args.edit[0]:
        parser.error("clipboard -e OLD must not be empty")

    path = data_path()
    try:
        return run(args, path)
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return 0
    except OSError as exc:
        print(f"clipboard: {exc}", file=sys.stderr)
        return 1


def run(args: argparse.Namespace, path: Path) -> int:
    if args.limit is not None:
        if args.limit:
            return set_limit(path, args.limit)
        print(format_limits(*read_limits()))
        return 0

    if args.path is not None:
        if args.path:
            return set_data_path(path, args.path)
        print(path)
        return 0

    if args.list is not None:
        entries = read_entries(path)
        if not entries:
            return _no_entries()
        pattern = args.list if isinstance(args.list, str) else None
        for entry in reversed(entries):
            if pattern is None or pattern in entry:
                print(display_text(entry))
        return 0

    if args.delete is not None:
        if isinstance(args.delete, str):
            return delete_containing(path, args.delete)
        return delete_entries(path)

    if args.edit is not None:
        if args.edit:
            return replace_in_entries(path, args.edit[0], args.edit[1])
        return edit_entries(path)

    if args.capture is not None:
        if args.capture == "on":
            return start_watcher()
        if args.capture == "off":
            return stop_watcher()
        if args.capture == "state":
            return watcher_state()
        text = read_clipboard()
        if text is None or not text.strip():
            print("clipboard: nothing to capture", file=sys.stderr)
            return 1
        if not fits_columns(text):
            print(_not_recorded(text), file=sys.stderr)
            return 0
        add_entry(path, text)
        if sys.stderr.isatty():
            print(f"\u2713 captured  {display_text(text)}", file=sys.stderr)
        return 0

    if args.text:
        text = " ".join(args.text)
        if not text.strip():
            print("clipboard: empty entry", file=sys.stderr)
            return 2
        if fits_columns(text):
            add_entry(path, text)
        else:
            print(_not_recorded(text), file=sys.stderr)
        if not copy_to_clipboard(text):
            print(text)
            print(
                "clipboard: no clipboard writer found; printed instead",
                file=sys.stderr,
            )
        return 0

    return pick_clipboard(path)


def _report_deleted(removed: int, kept: List[str]) -> None:
    if not sys.stderr.isatty():
        return
    if kept:
        print(f"\u2713 deleted {removed} entry(s)", file=sys.stderr)
    else:
        print(
            f"clipboard: deleted {removed} entry(s); history is now empty",
            file=sys.stderr,
        )


def _no_entries() -> int:
    print("clipboard: history is empty - add with: clipboard <text>", file=sys.stderr)
    return 1
