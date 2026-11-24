"""Background clipboard watcher used by ``clipboard -c on``."""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path

try:
    from .cli import (
        add_entry,
        data_path,
        read_clipboard,
        watch_pid_path,
    )
except ImportError:  # running as a plain script, e.g. from a source checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from clipboard_cli.cli import (  # noqa: E402
        add_entry,
        data_path,
        read_clipboard,
        watch_pid_path,
    )


def _poll_seconds() -> float:
    try:
        value = float(os.environ.get("CLIPBOARD_POLL", "0.5"))
    except ValueError:
        return 0.5
    return value if value > 0 else 0.5


def main() -> int:
    running = True

    def stop(_signum, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    interval = _poll_seconds()
    last: str | None = None
    try:
        while running:
            text = read_clipboard()
            if text is not None and text != last:
                last = text
                if text.strip():
                    add_entry(data_path(), text)
            time.sleep(interval)
    finally:
        try:
            pid = int(watch_pid_path().read_text(encoding="utf-8").strip())
            if pid == os.getpid():
                watch_pid_path().unlink()
        except (FileNotFoundError, OSError, ValueError):
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
