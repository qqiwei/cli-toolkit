"""mark - a tiny one-line note list with an fzf picker and clipboard copy.

Usage:
    mark <text>     record <text> (joins the arguments with spaces)
    mark            fuzzy-pick a mark with fzf and copy it to the clipboard;
                    Ctrl-D twice deletes, Ctrl-E twice edits the selection
    mark -l         list marks, newest first (mark -l PATTERN filters them)
    mark -d         fuzzy-pick a mark and delete it (or mark -d PATTERN)
    mark -e         fuzzy-pick a mark and edit it (or mark -e OLD NEW)
    mark -p         print the mark file path (or mark -p PATH to move it)
    mark -v         print the version

Storage is a plain UTF-8 text file outside the repository, one mark per line
(newest last).  Set MARK_FILE to keep the list somewhere else for one process,
or use ``mark -p PATH`` to move it and remember the new location.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from . import __version__, keypress

APP_NAME = "mark"
DEFAULT_PROMPT = "mark> "
EDIT_PROMPT = "edit> "
PICK_HEADER = "Ctrl-D twice: delete | Ctrl-E twice: edit"
KEY_HELPER = Path(__file__).with_name("keypress.py")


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


def add_marks(path: Path, texts: List[str]) -> List[str]:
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
        write_marks(path, marks)
    return marks


def split_text(args: List[str]) -> List[str]:
    """Turn the command line into one mark per non-empty line."""
    text = " ".join(args)
    return [line.strip() for line in text.splitlines() if line.strip()]


# ---------------------------------------------------------------------- picker


def select(items: List[str], query: str = "") -> Tuple[Optional[str], str]:
    """Pick one item.

    Returns ``(choice, query)``; ``choice`` is ``None`` when the picker was
    cancelled.  ``query`` is the text left in the fzf prompt, so callers that
    re-open the picker (``mark -d``) can keep the current filter.
    """
    if shutil.which(_fzf_exe()):
        return fzf_select(items, query)
    return numbered_select(items), ""


def _fzf_exe() -> str:
    return os.environ.get("MARK_FZF") or "fzf"


def fzf_select(items: List[str], query: str = "") -> Tuple[Optional[str], str]:
    prompt = os.environ.get("MARK_PROMPT", DEFAULT_PROMPT)
    cmd = [
        _fzf_exe(),
        "--height=40%",
        "--reverse",
        "--no-multi",
        "--print-query",
        "--prompt=" + prompt,
        "--query=" + query,
    ]
    try:
        proc = subprocess.run(
            cmd,
            input="\n".join(items) + "\n",
            text=True,
            stdout=subprocess.PIPE,
        )
    except OSError:
        return numbered_select(items), ""
    if proc.returncode != 0:
        return None, query
    # --print-query makes fzf emit the query first, then the selected line.
    lines = proc.stdout.splitlines()
    new_query = lines[0] if lines else query
    choice = lines[1] if len(lines) > 1 else None
    return choice, new_query


def fzf_select_with_actions(
    items: List[str], query: str = ""
) -> Tuple[Optional[str], str, Optional[dict]]:
    """Like :func:`fzf_select`, plus Ctrl-D / Ctrl-E two-press actions.

    The first press changes the prompt to ``delete?> `` or ``edit?> `` and
    the second press confirms on the same item.  Confirmation aborts fzf and
    leaves an action record for :func:`pick_marks`.
    """
    if not shutil.which(_fzf_exe()):
        return numbered_select(items), "", None

    prompt = os.environ.get("MARK_PROMPT", DEFAULT_PROMPT)
    fd, state_name = tempfile.mkstemp(prefix="mark-fzf-", suffix=".json")
    os.close(fd)
    os.unlink(state_name)
    helper = "{} {}".format(
        shlex.quote(sys.executable), shlex.quote(str(KEY_HELPER))
    )
    cmd = [
        _fzf_exe(),
        "--height=40%",
        "--reverse",
        "--no-multi",
        "--print-query",
        "--prompt=" + prompt,
        "--query=" + query,
        "--header=" + PICK_HEADER,
        "--bind=ctrl-d:transform:" + helper + " delete",
        "--bind=ctrl-e:transform:" + helper + " edit",
    ]
    env = os.environ.copy()
    env["MARK_FZF_STATE"] = state_name
    try:
        try:
            proc = subprocess.run(
                cmd,
                input="\n".join(items) + "\n",
                text=True,
                stdout=subprocess.PIPE,
                env=env,
            )
        except OSError:
            return numbered_select(items), "", None

        lines = proc.stdout.splitlines()
        new_query = lines[0] if lines else query
        state = keypress.read_state(Path(state_name))
        if (
            state
            and state.get("confirmed") is True
            and state.get("action") in ("delete", "edit")
            and isinstance(state.get("item"), str)
        ):
            return None, new_query, {
                "action": state["action"],
                "item": state["item"],
            }
        if proc.returncode != 0:
            return None, query, None
        choice = lines[1] if len(lines) > 1 else None
        return choice, new_query, None
    finally:
        try:
            os.unlink(state_name)
        except FileNotFoundError:
            pass


def numbered_select(items: List[str]) -> Optional[str]:
    """Minimal picker for machines without fzf."""
    for index, item in enumerate(items, 1):
        print(f"{index:3}  {item}")
    try:
        answer = input("select> ").strip()
    except (EOFError, KeyboardInterrupt):
        return None
    if not answer or answer.lower() in ("q", "quit"):
        return None
    if answer.isdigit() and 1 <= int(answer) <= len(items):
        return items[int(answer) - 1]
    print("mark: invalid selection", file=sys.stderr)
    return None


def edit_text(text: str) -> Optional[str]:
    """Let the user rewrite one mark; ``None`` when the edit was cancelled."""
    if shutil.which(_fzf_exe()):
        try:
            return fzf_edit(text)
        except OSError:
            pass
    return prompt_edit(text)


def fzf_edit(text: str) -> Optional[str]:
    """Edit ``text`` inside fzf, prefilled in its prompt.

    ``--phony`` shows the dummy input line instead of filtering it, so Enter
    always accepts whatever was typed into the prompt.
    """
    cmd = [
        _fzf_exe(),
        "--height=20%",
        "--reverse",
        "--no-multi",
        "--phony",
        "--print-query",
        "--prompt=" + EDIT_PROMPT,
        "--query=" + text,
    ]
    proc = subprocess.run(
        cmd,
        input=" \n",
        text=True,
        stdout=subprocess.PIPE,
    )
    if proc.returncode != 0:
        return None
    lines = proc.stdout.splitlines()
    return lines[0] if lines else text


def prompt_edit(text: str) -> Optional[str]:
    """Edit fallback: a plain prompt pre-filled with the current text."""
    try:
        import readline
    except ImportError:
        readline = None
    if readline is None:
        print(text)
    else:
        readline.set_startup_hook(lambda: readline.insert_text(text))
    try:
        return input(EDIT_PROMPT)
    except (EOFError, KeyboardInterrupt):
        return None
    finally:
        if readline is not None:
            readline.set_startup_hook()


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
        exe = _fzf_exe()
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
                "  fzf: not found (numbered picker; Ctrl-D/Ctrl-E unavailable); "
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
            "[-e [OLD NEW]] [-p [PATH]] [-v] [text ...]"
        ),
        description="Record one-line notes, then fuzzy-pick one to copy.",
        formatter_class=_MarkHelpFormatter,
        add_help=False,
        epilog=(
            "examples:\n"
            "  mark                pick and copy (Ctrl-D/Ctrl-E twice: delete/edit)\n"
            "  mark -l todo        list marks containing todo\n"
            "  mark -d temp        delete all marks containing temp\n"
            "  mark -e todo done   replace todo with done in all marks\n"
            "  mark -p             print the mark file path\n"
            "  mark -p ~/notes.txt copy marks there and use that path\n"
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
    """Normal picker with in-place Ctrl-D / Ctrl-E two-press actions."""
    query = ""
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
        choice, query, action = fzf_select_with_actions(
            list(reversed(marks)), query
        )
        if action is not None:
            item = action["item"]
            if action["action"] == "delete":
                if item in marks:
                    marks.remove(item)
                    write_marks(path, marks)
                    deleted += 1
                continue
            if item not in marks:
                continue
            text = edit_text(item)
            if text is None:
                continue
            text = text.strip()
            if not text:
                print("mark: empty mark", file=sys.stderr)
                continue
            updated = replace_mark(marks, item, text)
            if updated != marks:
                write_marks(path, updated)
                if sys.stderr.isatty():
                    print(f"\u2713 updated  {text}", file=sys.stderr)
            continue
        if choice is None:
            return 130
        print(choice)
        if not copy_to_clipboard(choice):
            print("mark: no clipboard tool found; printed instead", file=sys.stderr)
        return 0


def delete_marks(path: Path) -> int:
    """Keep the picker open after each deletion; Esc (or an empty list) ends it."""
    query = ""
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
        choice, query = select(list(reversed(marks)), query)
        if choice is None:
            return 130
        marks.remove(choice)
        write_marks(path, marks)
        deleted += 1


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
    while True:
        marks = read_marks(path)
        if not marks:
            return _no_marks()
        choice, query = select(list(reversed(marks)), query)
        if choice is None:
            return 130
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


def _no_marks() -> int:
    print("mark: no marks yet - add one with: mark <text>", file=sys.stderr)
    return 1
