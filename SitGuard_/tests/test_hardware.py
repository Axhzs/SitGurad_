"""Tests for the optional SitGuard 51 serial link (no real serial port needed)."""
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sitguard.hardware as hardware  # noqa: E402
from sitguard.hardware import HardwareLink, make_frame  # noqa: E402


class FakeSerial:
    def __init__(self, *args, **kwargs):
        self.writes = []
        self.closed = False

    def write(self, data):
        self.writes.append(bytes(data))
        return len(data)

    def close(self):
        self.closed = True

    @property
    def in_waiting(self):
        return 0

    def read(self, size):
        return b""


class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.old_serial = hardware.serial
        self.fake = FakeSerial()
        hardware.serial = types.SimpleNamespace(Serial=lambda *a, **k: self.fake)

    def tearDown(self):
        hardware.serial = self.old_serial

    def test_frame_encoding(self):
        self.assertEqual(make_frame(0x01, 0x05), bytes.fromhex("AA 55 01 05 FB"))

    def test_set_mask_writes_frame(self):
        link = HardwareLink("COM_TEST")
        link.set_mask(0x05)
        self.assertEqual(self.fake.writes[-1], bytes.fromhex("AA 55 01 05 FB"))

    def test_button_event_callback(self):
        events = []
        link = HardwareLink("COM_TEST", on_button=events.append)
        for value in make_frame(0x10, 0x01):
            link._feed(value)
        self.assertEqual(events, [True])


if __name__ == "__main__":
    unittest.main()
