"""Shared fzf picker and key helper for mark and clipboard.

The same file is shipped in both packages:

    packages/mark/mark_cli/picker.py
    packages/clipboard/clipboard_cli/picker.py

Edit ``packages/common/picker.py`` and run ``make sync-picker`` to refresh the
copies; CI runs ``make check-picker`` to keep them identical.

fzf runs this module from a ``transform`` binding for the Ctrl-D / Ctrl-E
two-press actions: the first press records a pending action and changes the
prompt; the second press on the same item records a confirmed action and
accepts fzf, so the marked (Tab-selected) items come back to the parent as
well as the action.

A ``transform-query`` binding runs it for Ctrl-V, which toggles fzf's
inverse-match mode (the ``!`` prefix, like ``grep -v``) for every word in the
query.

Callers that re-open the picker after an action (``mark -d`` and so on) pass
``focus`` so the cursor comes back to the same row instead of jumping to the
first match: fzf has no "remember the cursor" option, but ``pos`` can place it
once ``--sync`` has loaded the list.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, NamedTuple, Optional

PICK_HEADER = (
    "Tab: toggle+down | Enter: copy | "
    "Ctrl-D twice: delete selection | Ctrl-E twice: edit\n"
    "Ctrl-V: invert the query (show rows that do not match)"
)
PENDING_PROMPTS = {
    "delete": "delete?> ",
    "edit": "edit?> ",
}
STATE_ENV = "PICKER_FZF_STATE"


class Selection(NamedTuple):
    """Result of one picker run."""

    choices: List[str]
    query: str
    action: Optional[dict]


def state_path() -> Optional[Path]:
    value = os.environ.get(STATE_ENV)
    return Path(value) if value else None


def read_state(path: Optional[Path]) -> Optional[dict]:
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_state(path: Path, action: str, item: str, confirmed: bool) -> None:
    data = {"action": action, "item": item, "confirmed": confirmed}
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")


def invert_query(query: str) -> str:
    """Toggle fzf's inverse-match mode for every word in *query*.

    fzf already excludes the lines that contain a term when the term starts
    with ``!`` (``grep -v`` style).  Ctrl-V flips every word at once so the
    user does not have to type the prefix, and flips them back on the next
    press.  An empty query becomes ``!``: the query still matches everything,
    but whatever is typed next is negated.

    Inverting word by word keeps the toggle usable while typing: a space
    starts another negated term instead of turning the rest of the query back
    into a positive match.  The cost is that a phrase such as ``foo bar`` is
    excluded as "contains neither word" rather than as one literal phrase,
    which is the usual grep -v behaviour for several patterns.
    """
    if not query:
        return "!"
    terms = query.split(" ")
    if all(term.startswith("!") for term in terms if term):
        return " ".join(
            term[1:] if term.startswith("!") else term for term in terms
        )
    return " ".join(
        "!" + term if term and not term.startswith("!") else term
        for term in terms
    )


def _unknown_action(stderr: str) -> Optional[str]:
    """Name of the action an older fzf rejected, if that is why it failed."""
    match = re.search(r"unknown action: ([A-Za-z0-9_-]+)", stderr)
    return match.group(1) if match else None


def handle(action: str, label: Optional[str] = None) -> int:
    item = os.environ.get("FZF_CURRENT_ITEM", "")
    if action == "header":
        if label not in PENDING_PROMPTS:
            return 1
        print(label + "> " + item)
        return 0
    path = state_path()
    if path is None or action not in PENDING_PROMPTS:
        return 1
    state = read_state(path)
    if (
        state
        and state.get("confirmed") is False
        and state.get("action") == action
        and state.get("item") == item
    ):
        _write_state(path, action, item, True)
        print("accept")
        return 0
    _write_state(path, action, item, False)
    helper = "{} {}".format(
        shlex.quote(sys.executable), shlex.quote(str(Path(__file__).resolve()))
    )
    print(
        "change-prompt({0})+transform-header:{1} header {2}".format(
            PENDING_PROMPTS[action], helper, action
        )
    )
    return 0


def fzf_exe(env_var: str) -> str:
    return os.environ.get(env_var) or "fzf"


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
    print("picker: invalid selection", file=sys.stderr)
    return None


def _start_position(
    exe: str, items: List[str], query: str, focus: Optional[str]
) -> Optional[int]:
    """1-based row of ``focus`` in the view fzf opens for ``query``.

    fzf's ``pos`` action counts the rows that are left after filtering, so a
    query has to be resolved first; ``--filter`` prints those rows in the same
    order the interactive picker shows them.
    """
    if focus is None:
        return None
    rows = items
    if query:
        try:
            proc = subprocess.run(
                [exe, "--filter=" + query],
                input="\n".join(items) + "\n",
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=2,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0:
            return None
        rows = proc.stdout.splitlines()
    try:
        return rows.index(focus) + 1
    except ValueError:
        return None


def _run_fzf(
    cmd: List[str],
    items: List[str],
    env: dict,
    *,
    capture_stderr: bool = False,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        input="\n".join(items) + "\n",
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if capture_stderr else None,
        env=env,
    )


def select(
    items: List[str],
    *,
    fzf_var: str,
    prompt: str,
    query: str = "",
    header: Optional[str] = None,
    multi: bool = False,
    actions: bool = False,
    focus: Optional[str] = None,
) -> Selection:
    """Run fzf and return the selected items, query and optional action.

    ``multi`` enables Tab (toggle + move down) and makes every selected item
    come back in ``choices``.  ``actions`` adds the Ctrl-D / Ctrl-E two-press
    bindings backed by this module's key helper.  Ctrl-V is always bound: it
    toggles ``invert_query`` for the current query, like ``grep -v``.
    ``focus`` names the item the cursor should land on (instead of the first
    match); it is ignored when the item is not in the list or does not match
    ``query``.
    """
    exe = fzf_exe(fzf_var)
    if not shutil.which(exe):
        choice = numbered_select(items)
        return Selection([choice] if choice is not None else [], "", None)

    helper = "{} {}".format(
        shlex.quote(sys.executable),
        shlex.quote(str(Path(__file__).resolve())),
    )
    cmd = [exe, "--height=40%", "--reverse"]
    if multi:
        cmd.append("--multi")
    cmd += ["--print-query", "--prompt=" + prompt, "--query=" + query]
    if header:
        cmd.append("--header=" + header)

    # transform-query arrived with fzf 0.36; the retry below drops the binding
    # when an older fzf rejects it.
    invert_bind = "--bind=ctrl-v:transform-query:" + helper + " invert {q}"
    cmd.append(invert_bind)

    start = _start_position(exe, items, query, focus)
    focus_cmd: List[str] = []
    if start is not None:
        # --sync makes fzf load the whole list (and apply the query) before
        # ``start`` fires, so pos() counts the rows the user actually sees.
        focus_cmd = ["--sync", "--bind=start:pos({})".format(start)]

    state_name: Optional[str] = None
    env = os.environ.copy()
    if actions:
        fd, state_name = tempfile.mkstemp(prefix="picker-fzf-", suffix=".json")
        os.close(fd)
        os.unlink(state_name)
        cmd += [
            "--bind=ctrl-d:transform:" + helper + " delete",
            "--bind=ctrl-e:transform:" + helper + " edit",
        ]
        env[STATE_ENV] = state_name

    try:
        try:
            proc = _run_fzf(cmd + focus_cmd, items, env, capture_stderr=True)
            # Old fzf releases may not know transform-query or pos(); drop the
            # unsupported optional binding and try again instead of failing the
            # whole picker.
            while proc.returncode == 2 and "unknown action" in (
                proc.stderr or ""
            ):
                missing = _unknown_action(proc.stderr or "")
                if missing == "transform-query" and invert_bind in cmd:
                    cmd.remove(invert_bind)
                elif missing == "pos" and focus_cmd:
                    focus_cmd = []
                else:
                    break
                proc = _run_fzf(
                    cmd + focus_cmd, items, env, capture_stderr=True
                )
            if proc.stderr:
                sys.stderr.write(proc.stderr)
        except OSError:
            choice = numbered_select(items)
            return Selection([choice] if choice is not None else [], "", None)

        lines = proc.stdout.splitlines()
        new_query = lines[0] if lines else query
        if state_name is not None:
            state = read_state(Path(state_name))
            if (
                state
                and state.get("confirmed") is True
                and state.get("action") in ("delete", "edit")
                and isinstance(state.get("item"), str)
            ):
                return Selection(
                    lines[1:],
                    new_query,
                    {"action": state["action"], "item": state["item"]},
                )
        if proc.returncode != 0:
            return Selection([], query, None)
        return Selection(lines[1:], new_query, None)
    finally:
        if state_name is not None:
            try:
                os.unlink(state_name)
            except FileNotFoundError:
                pass


def edit(text: str, *, fzf_var: str, prompt: str) -> Optional[str]:
    """Edit ``text`` inside fzf, falling back to a plain prompt."""
    exe = fzf_exe(fzf_var)
    if not shutil.which(exe):
        return prompt_edit(text, prompt)
    cmd = [
        exe,
        "--height=20%",
        "--reverse",
        "--no-multi",
        "--phony",
        "--print-query",
        "--prompt=" + prompt,
        "--query=" + text,
    ]
    try:
        proc = subprocess.run(
            cmd, input=" \n", text=True, stdout=subprocess.PIPE
        )
    except OSError:
        return prompt_edit(text, prompt)
    if proc.returncode != 0:
        return None
    lines = proc.stdout.splitlines()
    return lines[0] if lines else text


def prompt_edit(text: str, prompt: str) -> Optional[str]:
    """Plain input fallback, pre-filled with the current text."""
    try:
        import readline
    except ImportError:
        readline = None
    if readline is None:
        print(text)
    try:
        if readline is None:
            return input(prompt)
        readline.set_startup_hook(lambda: readline.insert_text(text))
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        return None
    finally:
        if readline is not None:
            readline.set_startup_hook()


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "header":
        if len(sys.argv) != 3:
            return 2
        return handle("header", sys.argv[2])
    if len(sys.argv) >= 2 and sys.argv[1] == "invert":
        if len(sys.argv) != 3:
            return 2
        # transform-query reads the new query from stdout; no newline, so the
        # cursor stays at the end and the query is exactly what fzf sees.
        sys.stdout.write(invert_query(sys.argv[2]))
        return 0
    if len(sys.argv) != 2:
        return 2
    return handle(sys.argv[1])


if __name__ == "__main__":
    raise SystemExit(main())
