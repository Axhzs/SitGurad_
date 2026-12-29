"""Small cross-platform alert sounds kept on a background thread."""
from __future__ import annotations

import platform
import threading


def _pattern(kind: str):
    if kind == "break":
        return [(660, 160), (880, 220)]
    if kind == "distance":
        return [(880, 140), (880, 140)]
    return [(740, 160)]


def _run(kind: str) -> None:
    try:
        if platform.system() == "Windows":
            import winsound  # type: ignore

            for freq, ms in _pattern(kind):
                winsound.Beep(freq, ms)
        else:
            print("\a", end="", flush=True)
    except Exception:
        # A missing audio device must never crash the monitor.
        pass


def play_alert(kind: str) -> None:
    threading.Thread(target=_run, args=(kind,), daemon=True).start()
