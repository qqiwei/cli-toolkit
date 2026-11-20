"""Desktop notification that blocks until the user dismisses it.

macOS   : ``osascript`` ``display dialog`` (a modal window, needs a click on OK)
Linux   : ``notify-send --wait --action=default=OK`` (send-notify style, click
          required), falling back to ``zenity --info``
Other   : no blocking notifier available, a warning is logged instead
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from typing import List, Tuple

from .i18n import tr


class NotifierUnavailable(Exception):
    pass


def _apple_string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _macos_dialog(title: str, message: str) -> None:
    if sys.platform != "darwin":
        raise NotifierUnavailable("not macOS")
    if shutil.which("osascript") is None:
        raise NotifierUnavailable("osascript not found")

    button = tr("notify.button")
    lines = message.splitlines() or [""]
    script = ["set msg to " + _apple_string(lines[0])]
    for line in lines[1:]:
        script.append("set msg to msg & (ASCII character 10) & " + _apple_string(line))
    script.append(
        "display dialog msg with title " + _apple_string(title) + " "
        "buttons {" + _apple_string(button) + "} default button " + _apple_string(button) + " "
        "with icon note"
    )

    cmd: List[str] = ["osascript"]
    for line in script:
        cmd.extend(["-e", line])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "osascript failed")


def _linux_notify_send(title: str, message: str) -> None:
    if shutil.which("notify-send") is None:
        raise NotifierUnavailable("notify-send not found")
    proc = subprocess.run(
        [
            "notify-send",
            "--app-name=pomo",
            "--urgency=critical",
            "--icon=appointment-soon",
            "--wait",
            f"--action=default={tr('notify.button')}",
            title,
            message,
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "notify-send failed")


def _zenity(title: str, message: str) -> None:
    if shutil.which("zenity") is None:
        raise NotifierUnavailable("zenity not found")
    proc = subprocess.run(
        ["zenity", "--info", f"--title={title}", f"--text={message}", "--width=360"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "zenity failed")


def notify_and_wait(title: str, message: str) -> Tuple[bool, str, List[str]]:
    """Show a blocking notification.

    Returns ``(dismissed, backend, problems)``.  ``dismissed`` is True when the
    user actively closed the popup, i.e. when the pomo may be marked done.
    """
    problems: List[str] = []
    for backend in (_macos_dialog, _linux_notify_send, _zenity):
        name = backend.__name__.lstrip("_")
        try:
            backend(title, message)
            return True, name, problems
        except NotifierUnavailable as exc:
            problems.append(f"{name}: {exc}")
        except Exception as exc:  # noqa: BLE001 - never lose a finished pomo
            problems.append(f"{name}: {exc}")
    return False, "none", problems
