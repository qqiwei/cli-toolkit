"""mark - a tiny one-line note list with an fzf picker and clipboard copy.

Usage:
    mark <text>     record <text> (joins the arguments with spaces)
    mark            fuzzy-pick marks with fzf and copy the selection;
                    Tab toggles and moves down, Ctrl-D twice deletes,
                    Ctrl-E twice edits, Ctrl-V inverts the search
    mark -l         list marks, newest first (mark -l PATTERN filters them)
    mark -d         fuzzy-pick a mark and delete it (or mark -d PATTERN)
    mark -e         fuzzy-pick a mark and edit it (or mark -e OLD NEW)
    mark -p         print the mark file path (or mark -p PATH to move it)
    mark -L         print the mark limit (or mark -L NUM to cap the list)
    mark -v         print the version

Storage is a plain UTF-8 text file outside the repository, one mark per line
(newest last).  Set MARK_FILE to keep the list somewhere else for one process,
or use ``mark -p PATH`` to move it and remember the new location.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__, picker

APP_NAME = "mark"
DEFAULT_PROMPT = "mark> "
DEFAULT_LIMIT = 200
EDIT_PROMPT = "edit> "
FZF_ENV = "MARK_FZF"


# --------------------------------------------------------------------- storage


def _data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / APP_NAME


def config_path() -> Path:
    """Where the custom mark-file path is stored after ``mark -p PATH``."""
    return _data_dir() / "path"


def limit_path() -> Path:
    """Where the maximum number of marks is stored after ``mark -L NUM``."""
    return _data_dir() / "limit"


def read_limit() -> int:
    """Configured maximum number of marks (default 200)."""
    try:
        raw = limit_path().read_text(encoding="utf-8").strip()
    except (FileNotFoundError, OSError):
        return DEFAULT_LIMIT
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_LIMIT
    return value if value > 0 else DEFAULT_LIMIT


def write_limit(value: int) -> None:
    """Atomically store the mark limit, mode 0600."""
    path = limit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(str(value) + "\n")
    os.replace(str(tmp), str(path))


def data_path() -> Path:
    """Path of the mark file (MARK_FILE wins, then the saved path)."""
    env = os.environ.get("MARK_FILE")
    if env:
        return Path(env).expanduser()
    try:
        stored = config_path().read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        stored = ""
    if stored:
        return Path(stored).expanduser()
    return _data_dir() / "marks.txt"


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
        f"mark: {target} is older; overwrite? [y/N] ",
        file=sys.stderr,
        end="",
        flush=True,
    )
    answer = sys.stdin.readline()
    return answer.strip().lower() in ("y", "yes")


def set_data_path(current: Path, requested: str) -> int:
    """Copy the current marks to ``requested`` and make it the saved path."""
    if os.environ.get("MARK_FILE"):
        print(
            "mark: MARK_FILE is set; unset it before changing the path",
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
        print(f"mark: destination is a directory: {target}", file=sys.stderr)
        return 1

    if current.exists():
        if target.exists():
            src_mtime = current.stat().st_mtime_ns
            dst_mtime = target.stat().st_mtime_ns
            if dst_mtime > src_mtime:
                print(
                    f"mark: not overwritten: {target} is newer than {current}",
                    file=sys.stderr,
                )
                return 1
            if not _confirm_overwrite(target):
                print("mark: not changed", file=sys.stderr)
                return 0
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(current, target)
        os.chmod(target, 0o600)
    elif not target.exists():
        write_marks(target, [])

    _write_path_config(target)
    print(target)
    return 0


def set_limit(path: Path, requested: str) -> int:
    """Store the new mark limit and trim the list to it."""
    try:
        value = int(requested)
    except ValueError:
        value = 0
    if value <= 0:
        print("mark: --limit needs a positive number", file=sys.stderr)
        return 2
    write_limit(value)
    marks = read_marks(path)
    if len(marks) > value:
        write_marks(path, marks[-value:])
    print(value)
    return 0


def read_marks(path: Path) -> List[str]:
    """Read the mark file, dropping blank lines and trailing whitespace."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    marks = []
    for line in raw.splitlines():
        line = line.strip()
        if line:
            marks.append(line)
    return marks


def write_marks(path: Path, marks: List[str]) -> None:
    """Atomically replace the mark file, one mark per line, mode 0600."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        for mark in marks:
            handle.write(mark + "\n")
    os.replace(str(tmp), str(path))


def add_marks(
    path: Path, texts: List[str], limit: Optional[int] = None
) -> List[str]:
    """Add marks, moving duplicates to the end (newest) and dropping blanks."""
    marks = read_marks(path)
    added = 0
    for text in texts:
        line = text.strip()
        if not line:
            continue
        marks = [old for old in marks if old != line]
        marks.append(line)
        added += 1
    if added:
        if limit is None:
            limit = read_limit()
        if limit > 0 and len(marks) > limit:
            marks = marks[-limit:]
        write_marks(path, marks)
    return marks


def split_text(args: List[str]) -> List[str]:
    """Turn the command line into one mark per non-empty line."""
    text = " ".join(args)
    return [line.strip() for line in text.splitlines() if line.strip()]


# ---------------------------------------------------------------------- picker


def pick(
    items: List[str], query: str = "", focus: Optional[str] = None
) -> picker.Selection:
    """Pick one mark (Enter), keeping the query for repeated pickers."""
    return picker.select(
        items,
        fzf_var=FZF_ENV,
        prompt=os.environ.get("MARK_PROMPT", DEFAULT_PROMPT),
        query=query,
        focus=focus,
    )


def pick_with_actions(
    items: List[str], query: str = "", focus: Optional[str] = None
) -> picker.Selection:
    """Pick marks with Tab multi-select and Ctrl-D / Ctrl-E actions."""
    return picker.select(
        items,
        fzf_var=FZF_ENV,
        prompt=os.environ.get("MARK_PROMPT", DEFAULT_PROMPT),
        query=query,
        header=picker.PICK_HEADER,
        multi=True,
        actions=True,
        focus=focus,
    )


def focus_after(displays: List[str], index: int) -> Optional[str]:
    """Row to highlight after the row at ``index`` was removed or changed."""
    if not displays:
        return None
    return displays[min(index, len(displays) - 1)]


def edit_text(text: str) -> Optional[str]:
    """Let the user rewrite one mark; ``None`` when the edit was cancelled."""
    return picker.edit(text, fzf_var=FZF_ENV, prompt=EDIT_PROMPT)


# ------------------------------------------------------------------- clipboard


def clipboard_candidates() -> List[List[str]]:
    if sys.platform == "darwin":
        return [["pbcopy"]]
    if os.name == "nt":
        return [["clip"]]
    candidates = []
    if os.environ.get("WAYLAND_DISPLAY"):
        candidates.append(["wl-copy"])
    candidates += [
        ["xclip", "-selection", "clipboard"],
        ["xsel", "--clipboard", "--input"],
        ["wl-copy"],
    ]
    return candidates


def copy_to_clipboard(text: str) -> bool:
    for cmd in clipboard_candidates():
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


# ------------------------------------------------------------------------ cli


class _MarkHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Show ``-e`` as taking the pair ``OLD NEW``, not a variadic list."""

    def _format_args(self, action, default_metavar):
        if action.dest == "edit" and action.nargs == argparse.ZERO_OR_MORE:
            return "[OLD NEW]"
        return super()._format_args(action, default_metavar)


class _HelpAction(argparse.Action):
    """Print normal help, then show runtime dependency status."""

    def __init__(self, option_strings, dest=argparse.SUPPRESS,
                 default=argparse.SUPPRESS, help=None):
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
        tools = [
            cmd[0]
            for cmd in clipboard_candidates()
            if shutil.which(cmd[0])
        ]
        if tools:
            print("  clipboard: " + ", ".join(tools))
        else:
            print("  clipboard: not found (selected marks will be printed)")
        parser.exit(0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mark",
        usage=(
            "%(prog)s [-h] [-l [PATTERN]] [-d [PATTERN]] "
            "[-e [OLD NEW]] [-p [PATH]] [-L [NUM]] [-v] [text ...]"
        ),
        description="Record one-line notes, then fuzzy-pick one to copy.",
        formatter_class=_MarkHelpFormatter,
        add_help=False,
        epilog=(
            "examples:\n"
            "  mark                pick and copy (Ctrl-D/Ctrl-E twice: delete/edit;\n"
            "                      Ctrl-V: invert the search)\n"
            "  mark -l todo        list marks containing todo\n"
            "  mark -d temp        delete all marks containing temp\n"
            "  mark -e todo done   replace todo with done in all marks\n"
            "  mark -p             print the mark file path\n"
            "  mark -p ~/notes.txt copy marks there and use that path\n"
            "  mark -L             print the mark limit (default: 200)\n"
            "  mark -L 50          keep at most 50 marks\n"
            "  mark -v             print the version\n"
            "\n"
            "no-argument -d / -e open the interactive picker; -l PATTERN,\n"
            "-d PATTERN and -e OLD NEW work in bulk"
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
        help="text to record; -l/-d take PATTERN, -e takes OLD NEW",
    )
    parser.add_argument(
        "-l",
        "--list",
        nargs="?",
        const=True,
        default=None,
        metavar="PATTERN",
        help="list marks, newest first; PATTERN filters by literal substring",
    )
    parser.add_argument(
        "-d",
        "--delete",
        nargs="?",
        const=True,
        default=None,
        metavar="PATTERN",
        help="delete repeatedly; PATTERN deletes all matching marks",
    )
    parser.add_argument(
        "-e",
        "--edit",
        nargs="*",
        default=None,
        metavar=("OLD", "NEW"),
        help="edit repeatedly; OLD NEW replaces in all marks",
    )
    parser.add_argument(
        "-p",
        "--path",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="print the mark file path; with PATH copy marks there and save it",
    )
    parser.add_argument(
        "-L",
        "--limit",
        nargs="?",
        const="",
        default=None,
        metavar="NUM",
        help="max marks to keep (default: 200); without NUM print it",
    )
    parser.add_argument(
        "-v", "--version", action="version", version="mark " + __version__
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    list_active = args.list is not None
    delete_active = args.delete is not None
    edit_active = args.edit is not None
    path_active = args.path is not None
    limit_active = args.limit is not None

    if limit_active and (
        args.text or list_active or delete_active or edit_active or path_active
    ):
        parser.error("--limit cannot be combined with other arguments")
    if list_active and (delete_active or edit_active or path_active):
        parser.error("--list cannot be combined with other flags")
    if path_active and (args.text or delete_active or edit_active or list_active):
        parser.error("--path cannot be combined with other arguments")
    if delete_active and edit_active:
        parser.error("use only one of: --delete, --edit")
    if list_active and args.text:
        parser.error("mark -l takes at most one PATTERN")
    if delete_active and args.text:
        parser.error("mark -d takes at most one PATTERN")
    if edit_active and args.text:
        parser.error("mark -e takes OLD and NEW, or no arguments to pick")
    if list_active and isinstance(args.list, str) and not args.list:
        parser.error("mark -l PATTERN must not be empty")
    if delete_active and isinstance(args.delete, str) and not args.delete:
        parser.error("mark -d PATTERN must not be empty")
    if edit_active and args.edit and len(args.edit) != 2:
        parser.error("mark -e takes OLD and NEW, or no arguments to pick")
    if edit_active and args.edit and not args.edit[0]:
        parser.error("mark -e OLD must not be empty")

    path = data_path()
    try:
        return run(args, path)
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return 0
    except OSError as exc:
        print(f"mark: {exc}", file=sys.stderr)
        return 1


def run(args: argparse.Namespace, path: Path) -> int:
    if args.limit is not None:
        if args.limit:
            return set_limit(path, args.limit)
        print(read_limit())
        return 0

    if args.path is not None:
        if args.path:
            return set_data_path(path, args.path)
        print(path)
        return 0

    if args.list is not None:
        marks = read_marks(path)
        if not marks:
            return _no_marks()
        pattern = args.list if isinstance(args.list, str) else None
        for mark in reversed(marks):
            if pattern is None or pattern in mark:
                print(mark)
        return 0

    if args.delete is not None:
        if isinstance(args.delete, str):
            return delete_containing(path, args.delete)
        return delete_marks(path)

    if args.edit is not None:
        if args.edit:
            return replace_in_marks(path, args.edit[0], args.edit[1])
        return edit_marks(path)

    if args.text:
        texts = split_text(args.text)
        if not texts:
            print("mark: empty mark", file=sys.stderr)
            return 2
        marks = add_marks(path, texts)
        if sys.stderr.isatty():
            if len(texts) == 1:
                print(f"\u2713 marked  {texts[0]}", file=sys.stderr)
            else:
                print(f"\u2713 marked {len(texts)} lines", file=sys.stderr)
        return 0

    marks = read_marks(path)
    if not marks:
        return _no_marks()
    return pick_marks(path)


def pick_marks(path: Path) -> int:
    """Normal picker with Tab multi-select and Ctrl-D / Ctrl-E actions."""
    query = ""
    focus: Optional[str] = None
    deleted = 0
    while True:
        marks = read_marks(path)
        if not marks:
            if deleted:
                print(
                    f"mark: deleted {deleted} mark(s); the list is now empty",
                    file=sys.stderr,
                )
                return 0
            return _no_marks()
        displays = list(reversed(marks))
        result = pick_with_actions(displays, query, focus)
        query = result.query
        action = result.action
        if action is not None:
            item = action["item"]
            if action["action"] == "delete":
                targets = result.choices or [item]
                index = (
                    displays.index(targets[0]) if targets[0] in displays else 0
                )
                removed = 0
                for target in targets:
                    if target in marks:
                        marks.remove(target)
                        removed += 1
                if removed:
                    write_marks(path, marks)
                    deleted += removed
                # The row that took the deleted one's place keeps the cursor.
                focus = focus_after(list(reversed(marks)), index)
                continue
            if item not in marks:
                focus = item
                continue
            text = edit_text(item)
            if text is None:
                focus = item
                continue
            text = text.strip()
            if not text:
                print("mark: empty mark", file=sys.stderr)
                focus = item
                continue
            updated = replace_mark(marks, item, text)
            if updated != marks:
                write_marks(path, updated)
                if sys.stderr.isatty():
                    print(f"\u2713 updated  {text}", file=sys.stderr)
            focus = text
            continue
        if not result.choices:
            return 130
        text = "\n".join(result.choices)
        print(text)
        if not copy_to_clipboard(text):
            print("mark: no clipboard tool found; printed instead", file=sys.stderr)
        return 0


def delete_marks(path: Path) -> int:
    """Keep the picker open after each deletion; Esc (or an empty list) ends it."""
    query = ""
    focus: Optional[str] = None
    deleted = 0
    while True:
        marks = read_marks(path)
        if not marks:
            if deleted:
                print(
                    f"mark: deleted {deleted} mark(s); the list is now empty",
                    file=sys.stderr,
                )
                return 0
            return _no_marks()
        displays = list(reversed(marks))
        result = pick(displays, query, focus)
        query = result.query
        if not result.choices:
            return 130
        index = displays.index(result.choices[0])
        marks.remove(result.choices[0])
        write_marks(path, marks)
        deleted += 1
        focus = focus_after(list(reversed(marks)), index)


def delete_containing(path: Path, pattern: str) -> int:
    """Delete every mark that contains ``pattern`` as a literal substring."""
    if not pattern:
        print("mark: empty pattern", file=sys.stderr)
        return 2
    marks = read_marks(path)
    if not marks:
        return _no_marks()
    kept = [mark for mark in marks if pattern not in mark]
    removed = len(marks) - len(kept)
    if not removed:
        return 0
    write_marks(path, kept)
    if sys.stderr.isatty():
        if kept:
            print(f"\u2713 deleted {removed} mark(s)", file=sys.stderr)
        else:
            print(
                f"mark: deleted {removed} mark(s); the list is now empty",
                file=sys.stderr,
            )
    return 0


def replace_in_marks(path: Path, old: str, new: str) -> int:
    """Replace every literal occurrence of ``old`` with ``new`` in all marks."""
    if not old:
        print("mark: empty search text", file=sys.stderr)
        return 2
    marks = read_marks(path)
    if not marks:
        return _no_marks()
    changed = 0
    updated: List[str] = []
    for mark in marks:
        if old in mark:
            changed += 1
            mark = mark.replace(old, new).strip()
        if not mark:
            continue
        # A replacement can create a duplicate; keep the newest copy.
        updated = [other for other in updated if other != mark]
        updated.append(mark)
    if updated == marks:
        return 0
    write_marks(path, updated)
    if sys.stderr.isatty():
        if updated:
            print(f"\u2713 replaced in {changed} mark(s)", file=sys.stderr)
        else:
            print(
                f"mark: replaced in {changed} mark(s); the list is now empty",
                file=sys.stderr,
            )
    return 0


def replace_mark(marks: List[str], choice: str, text: str) -> List[str]:
    """Return ``marks`` with ``choice`` replaced, dropping a duplicate of ``text``."""
    index = marks.index(choice)
    # Keep the edited mark where it was; drop an older copy of the new text.
    return [
        text if i == index else mark
        for i, mark in enumerate(marks)
        if i == index or mark != text
    ]


def edit_marks(path: Path) -> int:
    """Keep the picker open after each edit; Esc at the picker ends it."""
    query = ""
    focus: Optional[str] = None
    while True:
        marks = read_marks(path)
        if not marks:
            return _no_marks()
        displays = list(reversed(marks))
        result = pick(displays, query, focus)
        query = result.query
        if not result.choices:
            return 130
        choice = result.choices[0]
        text = edit_text(choice)
        if text is None:
            return 130
        text = text.strip()
        if not text:
            print("mark: empty mark", file=sys.stderr)
            return 2
        updated = replace_mark(marks, choice, text)
        if updated != marks:
            write_marks(path, updated)
            if sys.stderr.isatty():
                print(f"\u2713 updated  {text}", file=sys.stderr)
        focus = text


def _no_marks() -> int:
    print("mark: no marks yet - add one with: mark <text>", file=sys.stderr)
    return 1
