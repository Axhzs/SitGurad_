"""Short startup splash animation for SitGuard."""
from __future__ import annotations

import time
import tkinter as tk

BG = "#0f172a"
TITLE = "SitGuard"
SUBTITLE = "本地坐姿与用眼距离提醒 · 画面不保存、不上传"

WIDTH = 560
HEIGHT = 260


class SplashScreen:
    """Borderless, centered splash with fade-in and progress animation."""

    def __init__(self, root: tk.Tk, on_done, title: str = TITLE, subtitle: str = SUBTITLE):
        self.root = root
        self.on_done = on_done
        self._closed = False

        top = tk.Toplevel(root)
        self.top = top
        top.overrideredirect(True)
        top.configure(bg=BG)
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        x = max(0, (sw - WIDTH) // 2)
        y = max(0, (sh - HEIGHT) // 2)
        top.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")
        try:
            top.attributes("-alpha", 0.0)
            top.attributes("-topmost", True)
        except tk.TclError:
            pass

        self.canvas = tk.Canvas(
            top,
            width=WIDTH,
            height=HEIGHT,
            bg=BG,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        # Same content as the removed main-header block.
        self.canvas.create_text(
            WIDTH / 2,
            96,
            text=title,
            fill="white",
            font=("Segoe UI", 34, "bold"),
        )
        self.canvas.create_text(
            WIDTH / 2,
            146,
            text=subtitle,
            fill="#cbd5e1",
            font=("Microsoft YaHei UI", 11),
        )

        # A small loading line under the subtitle.
        track_y = 204
        self.track = self.canvas.create_rectangle(
            130, track_y, WIDTH - 130, track_y + 4,
            fill="#1e293b", outline="",
        )
        self.bar = self.canvas.create_rectangle(
            130, track_y, 130, track_y + 4,
            fill="#2563eb", outline="",
        )
        self._track_y = track_y
        self._start = time.monotonic()

        self.top.lift()
        self.top.focus_force()
        self.root.after(16, self._tick)

    def _set_alpha(self, value: float) -> None:
        try:
            self.top.attributes("-alpha", max(0.0, min(1.0, value)))
        except tk.TclError:
            pass

    def _tick(self) -> None:
        if self._closed:
            return
        t = time.monotonic() - self._start

        # 0.35s fade-in, 0.9s progress, then keep the splash visible while
        # the camera/Pose model initializes; close it once the main window is ready.
        if t < 0.35:
            alpha = t / 0.35
            progress = 0.0
        elif t < 1.25:
            alpha = 1.0
            progress = (t - 0.35) / 0.9
        elif t < 1.65:
            alpha = 1.0
            progress = 1.0
        else:
            self._set_alpha(1.0)
            self._finish()
            return

        self._set_alpha(alpha)
        progress = max(0.0, min(1.0, progress))
        x1 = 130 + (WIDTH - 260) * progress
        self.canvas.coords(self.bar, 130, self._track_y, x1, self._track_y + 4)
        self.root.after(16, self._tick)

    def _finish(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self.on_done is not None:
                self.on_done()
        finally:
            try:
                self.top.destroy()
            except tk.TclError:
                pass
