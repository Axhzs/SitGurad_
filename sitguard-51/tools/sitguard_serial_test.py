#!/usr/bin/env python3
"""PC-side serial tester for the SitGuard STC89C52RC hardware terminal.

Examples:
    python sitguard_serial_test.py --port COM5 --demo
    python sitguard_serial_test.py --port COM5 --mask 0x05
    python sitguard_serial_test.py --port COM5 --mask 0x00 --listen
"""
from __future__ import annotations

import argparse
import time

FRAME_HEAD = 0xAA
FRAME_SYNC = 0x55

CMD_SET_ALERT = 0x01
CMD_SET_PAUSED = 0x02
CMD_EVT_BUTTON = 0x10
CMD_EVT_HELLO = 0x11

ALERT_NAMES = {
    0x01: "distance",
    0x02: "slouch",
    0x04: "tilt",
    0x08: "break",
}


def frame(cmd: int, payload: int) -> bytes:
    return bytes(
        [
            FRAME_HEAD,
            FRAME_SYNC,
            cmd & 0xFF,
            payload & 0xFF,
            (FRAME_HEAD ^ FRAME_SYNC ^ cmd ^ payload) & 0xFF,
        ]
    )


def describe_mask(mask: int) -> str:
    names = [name for bit, name in ALERT_NAMES.items() if mask & bit]
    return ", ".join(names) if names else "none"


class EventReader:
    """Small parser for MCU -> PC event frames."""

    def __init__(self):
        self._state = 0
        self._cmd = 0
        self._data = 0

    def feed(self, value: int):
        if self._state == 0:
            if value == FRAME_HEAD:
                self._state = 1
        elif self._state == 1:
            if value == FRAME_SYNC:
                self._state = 2
            elif value == FRAME_HEAD:
                self._state = 1
            else:
                self._state = 0
        elif self._state == 2:
            self._cmd = value
            self._state = 3
        elif self._state == 3:
            self._data = value
            self._state = 4
        else:
            if value == (FRAME_HEAD ^ FRAME_SYNC ^ self._cmd ^ self._data) & 0xFF:
                if self._cmd == CMD_EVT_BUTTON:
                    action = "paused" if self._data else "running"
                    print(f"<- button event: {action}", flush=True)
                elif self._cmd == CMD_EVT_HELLO:
                    print("<- MCU hello", flush=True)
            self._state = 0


def main() -> int:
    parser = argparse.ArgumentParser(description="SitGuard 51 serial tester")
    parser.add_argument("--port", required=True, help="e.g. COM5 or /dev/ttyUSB0")
    parser.add_argument("--baud", type=int, default=9600)
    parser.add_argument("--demo", action="store_true", help="send each alert in turn")
    parser.add_argument("--mask", type=lambda text: int(text, 0), default=0x0F,
                        help="alert bitmask: 1=distance 2=slouch 4=tilt 8=break")
    parser.add_argument("--seconds", type=float, default=3.0)
    parser.add_argument("--listen", action="store_true", help="listen for button/hello events")
    args = parser.parse_args()

    try:
        import serial  # type: ignore
    except ImportError:
        print("Please install pyserial first: python -m pip install pyserial")
        return 2

    with serial.Serial(args.port, args.baud, timeout=0.1) as ser:
        time.sleep(0.5)
        reader = EventReader()

        if args.demo:
            sequence = [
                ("distance", 0x01),
                ("slouch", 0x02),
                ("tilt", 0x04),
                ("break", 0x08),
                ("none", 0x00),
            ]
            for name, mask in sequence:
                ser.write(frame(CMD_SET_ALERT, mask))
                print(f"-> alert: {name} (mask=0x{mask:02X})", flush=True)
                time.sleep(1.3)
        else:
            total = args.seconds
            ser.write(frame(CMD_SET_ALERT, args.mask))
            print(f"-> alert mask=0x{args.mask:02X} ({describe_mask(args.mask)})", flush=True)
            if args.listen:
                print("Listening for MCU events. Press K3 to test the pause button...", flush=True)
                end = time.time() + total
                while time.time() < end:
                    data = ser.read(32)
                    for value in data:
                        reader.feed(value)
            else:
                time.sleep(total)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
