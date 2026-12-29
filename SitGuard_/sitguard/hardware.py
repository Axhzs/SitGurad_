"""Optional serial link to the SitGuard 51 hardware terminal.

The hardware protocol is intentionally tiny and matches the C51 firmware:
    AA 55 CMD DATA XOR
The link never blocks the UI: opening/retrying and reading are done from the
Tk main loop with short timeouts.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

try:  # pyserial is optional so the core/app still runs without hardware.
    import serial  # type: ignore
except Exception:  # pragma: no cover - depends on local installation
    serial = None

FRAME_HEAD = 0xAA
FRAME_SYNC = 0x55
CMD_SET_ALERT = 0x01
CMD_SET_PAUSED = 0x02
CMD_EVT_BUTTON = 0x10
CMD_EVT_HELLO = 0x11

MASK_DISTANCE = 0x01
MASK_SLOUCH = 0x02
MASK_TILT = 0x04
MASK_BREAK = 0x08


def make_frame(cmd: int, payload: int) -> bytes:
    cmd &= 0xFF
    payload &= 0xFF
    return bytes(
        [FRAME_HEAD, FRAME_SYNC, cmd, payload, (FRAME_HEAD ^ FRAME_SYNC ^ cmd ^ payload) & 0xFF]
    )


class HardwareLink:
    """Best-effort serial link; failures are reported as status, not exceptions."""

    def __init__(
        self,
        port: str = "",
        baud: int = 9600,
        on_button: Optional[Callable[[bool], None]] = None,
        reconnect_seconds: float = 2.0,
    ):
        self.port = (port or "").strip()
        self.baud = int(baud)
        self.on_button = on_button
        self.reconnect_seconds = max(0.5, float(reconnect_seconds))
        self._ser = None
        self._next_retry = 0.0
        self._last_mask: Optional[int] = None
        self._last_mask_sent = 0.0
        self._last_paused: Optional[int] = None
        self._last_paused_sent = 0.0
        self._parser_state = 0
        self._parser_cmd = 0
        self._parser_data = 0
        self.last_error = ""
        self.hello_seen = False

        if self.port and serial is not None:
            self._try_open()

    # ----------------------------------------------------------------- status
    @property
    def configured(self) -> bool:
        return bool(self.port)

    @property
    def connected(self) -> bool:
        return self._ser is not None

    @property
    def status_text(self) -> str:
        if not self.port:
            return "硬件：未配置"
        if serial is None:
            return "硬件：缺少 pyserial"
        if self._ser is not None:
            return f"硬件：{self.port} 已连接"
        return f"硬件：{self.port} 未连接"

    # ------------------------------------------------------------------ open
    def _try_open(self) -> None:
        if not self.port or serial is None:
            return
        try:
            self._ser = serial.Serial(
                self.port,
                self.baud,
                timeout=0,
                write_timeout=0.05,
            )
            self._last_mask = None
            self._last_paused = None
            self._parser_state = 0
            self.last_error = ""
        except Exception as exc:
            self._ser = None
            self.last_error = str(exc)

    def _close(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None
        self._last_mask = None
        self._last_paused = None
        self._parser_state = 0

    def close(self) -> None:
        self._close()

    # ------------------------------------------------------------------ poll
    def poll(self) -> None:
        if not self.port or serial is None:
            return
        now = time.monotonic()
        if self._ser is None:
            if now < self._next_retry:
                return
            self._try_open()
            if self._ser is None:
                self._next_retry = now + self.reconnect_seconds
                return

        try:
            waiting = int(getattr(self._ser, "in_waiting", 0))
            if waiting:
                data = self._ser.read(waiting)
                for value in data:
                    self._feed(int(value))
        except Exception as exc:
            self.last_error = str(exc)
            self._close()
            self._next_retry = now + self.reconnect_seconds

    def _feed(self, value: int) -> None:
        if self._parser_state == 0:
            if value == FRAME_HEAD:
                self._parser_state = 1
        elif self._parser_state == 1:
            if value == FRAME_SYNC:
                self._parser_state = 2
            elif value == FRAME_HEAD:
                self._parser_state = 1
            else:
                self._parser_state = 0
        elif self._parser_state == 2:
            self._parser_cmd = value
            self._parser_state = 3
        elif self._parser_state == 3:
            self._parser_data = value
            self._parser_state = 4
        else:
            expected = (FRAME_HEAD ^ FRAME_SYNC ^ self._parser_cmd ^ self._parser_data) & 0xFF
            if value == expected:
                if self._parser_cmd == CMD_EVT_BUTTON and self.on_button is not None:
                    try:
                        self.on_button(bool(self._parser_data))
                    except Exception:
                        pass
                elif self._parser_cmd == CMD_EVT_HELLO:
                    self.hello_seen = True
            self._parser_state = 0

    # ---------------------------------------------------------------- writes
    def _write(self, cmd: int, payload: int) -> bool:
        if self._ser is None:
            return False
        try:
            self._ser.write(make_frame(cmd, payload))
            self.last_error = ""
            return True
        except Exception as exc:
            self.last_error = str(exc)
            self._close()
            self._next_retry = time.monotonic() + self.reconnect_seconds
            return False

    def set_mask(self, mask: int, force: bool = False, periodic: float = 1.0) -> None:
        """Send the four-alert bitmask. Re-send periodically for easy recovery."""
        mask &= 0x0F
        now = time.monotonic()
        if (
            not force
            and self._last_mask == mask
            and now - self._last_mask_sent < periodic
        ):
            return
        if self._write(CMD_SET_ALERT, mask):
            self._last_mask = mask
            self._last_mask_sent = now

    def set_paused(self, paused: bool, force: bool = False) -> None:
        value = 1 if paused else 0
        now = time.monotonic()
        if not force and self._last_paused == value:
            return
        if self._write(CMD_SET_PAUSED, value):
            self._last_paused = value
            self._last_paused_sent = now
