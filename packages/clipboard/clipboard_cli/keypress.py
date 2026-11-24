"""fzf key helper for clipboard: two-press delete / edit confirmation.

fzf runs this from a ``transform`` binding.  The first press records a pending
action and changes the prompt; the second press on the same item records a
confirmed action and aborts fzf so the parent process can apply it.
"""

from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path
from typing import Optional

PENDING_PROMPTS = {
    "delete": "delete?> ",
    "edit": "edit?> ",
}


def _state_path() -> Optional[Path]:
    value = os.environ.get("CLIPBOARD_FZF_STATE")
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


def handle(action: str, label: Optional[str] = None) -> int:
    item = os.environ.get("FZF_CURRENT_ITEM", "")
    if action == "header":
        if label not in PENDING_PROMPTS:
            return 1
        print(label + "> " + item)
        return 0
    path = _state_path()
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
        print("abort")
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


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "header":
        if len(sys.argv) != 3:
            return 2
        return handle("header", sys.argv[2])
    if len(sys.argv) != 2:
        return 2
    return handle(sys.argv[1])


if __name__ == "__main__":
    raise SystemExit(main())
