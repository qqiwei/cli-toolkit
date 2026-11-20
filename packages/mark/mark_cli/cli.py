"""mark - a tiny one-line note list with an fzf picker and clipboard copy.

Usage:
    mark <text>     record <text> (joins the arguments with spaces)
    mark            fuzzy-pick a mark with fzf and copy it to the clipboard
    mark -l         list marks, newest first
    mark -d         fuzzy-pick a mark and delete it
    mark -m         fuzzy-pick a mark and edit its text
    mark --path     print the mark file path

Storage is a plain UTF-8 text file outside the repository, one mark per line
(newest last).  Set MARK_FILE to keep the list somewhere else.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from . import __version__

APP_NAME = "mark"
DEFAULT_PROMPT = "mark> "
EDIT_PROMPT = "edit> "


# --------------------------------------------------------------------- storage


def data_path() -> Path:
    """Path of the mark file (override with ``MARK_FILE``)."""
    env = os.environ.get("MARK_FILE")
    if env:
        return Path(env).expanduser()
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / APP_NAME / "marks.txt"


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mark",
        description="Record one-line notes, then fuzzy-pick one to copy.",
    )
    parser.add_argument(
        "text",
        nargs="*",
        help="text to record; omit it to pick a mark and copy it",
    )
    parser.add_argument(
        "-l", "--list", action="store_true", help="list marks, newest first"
    )
    parser.add_argument(
        "-d", "--delete", action="store_true", help="pick a mark and delete it"
    )
    parser.add_argument(
        "-m", "--modify", action="store_true", help="pick a mark and edit its text"
    )
    parser.add_argument(
        "--path", action="store_true", help="print the mark file path"
    )
    parser.add_argument(
        "-V", "--version", action="version", version="mark " + __version__
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if sum([bool(args.text), args.list, args.delete, args.modify, args.path]) > 1:
        parser.error("use only one of: text, --list, --delete, --modify, --path")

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
    if args.path:
        print(path)
        return 0

    if args.list:
        marks = read_marks(path)
        if not marks:
            return _no_marks()
        for mark in reversed(marks):
            print(mark)
        return 0

    if args.delete:
        return delete_marks(path)

    if args.modify:
        return modify_marks(path)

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
    choice, _ = select(list(reversed(marks)))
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


def modify_marks(path: Path) -> int:
    """Pick a mark, edit its text and save it in place."""
    marks = read_marks(path)
    if not marks:
        return _no_marks()
    choice, _ = select(list(reversed(marks)))
    if choice is None:
        return 130
    text = edit_text(choice)
    if text is None:
        return 130
    text = text.strip()
    if not text:
        print("mark: empty mark", file=sys.stderr)
        return 2
    index = marks.index(choice)
    # Keep the edited mark where it was; drop an older copy of the new text.
    updated = [
        text if i == index else mark
        for i, mark in enumerate(marks)
        if i == index or mark != text
    ]
    if updated == marks:
        return 0
    write_marks(path, updated)
    if sys.stderr.isatty():
        print(f"\u2713 updated  {text}", file=sys.stderr)
    return 0


def _no_marks() -> int:
    print("mark: no marks yet - add one with: mark <text>", file=sys.stderr)
    return 1
