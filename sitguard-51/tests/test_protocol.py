"""Host-side checks for the SitGuard 51 serial frame format."""
import contextlib
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from sitguard_serial_test import (  # noqa: E402
    CMD_EVT_BUTTON,
    CMD_SET_ALERT,
    EventReader,
    frame,
)


class ProtocolTests(unittest.TestCase):
    def test_frame_examples(self):
        self.assertEqual(frame(CMD_SET_ALERT, 0x01), bytes.fromhex("AA 55 01 01 FF"))
        self.assertEqual(frame(CMD_SET_ALERT, 0x05), bytes.fromhex("AA 55 01 05 FB"))
        self.assertEqual(frame(CMD_SET_ALERT, 0x0F), bytes.fromhex("AA 55 01 0F F1"))
        self.assertEqual(frame(CMD_SET_ALERT, 0x00), bytes.fromhex("AA 55 01 00 FE"))

    def test_event_parser(self):
        reader = EventReader()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            for value in frame(CMD_EVT_BUTTON, 0x01):
                reader.feed(value)
        self.assertIn("paused", out.getvalue())

    def test_event_parser_ignores_bad_checksum(self):
        reader = EventReader()
        bad = bytearray(frame(CMD_EVT_BUTTON, 0x01))
        bad[-1] ^= 0xFF
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            for value in bad:
                reader.feed(value)
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
