"""Tests for SQLite statistics storage (no camera required)."""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sitguard.storage import StatsStore  # noqa: E402


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "stats.db"
        self.store = StatsStore(self.db)
        self.ts = datetime(2026, 12, 27, 10, 0, 0).timestamp()

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_session_and_alert_summary(self):
        sid = self.store.start_session(self.ts)
        self.store.add_alert("distance", "test alert", self.ts + 5)
        self.store.update_session(sid, 30.0, 1)
        self.store.finish_session(sid, self.ts + 40, 30.0, 1)
        summary = self.store.today_summary(self.ts + 60)
        self.assertEqual(summary["sessions"], 1)
        self.assertAlmostEqual(summary["seconds"], 30.0)
        self.assertEqual(summary["alerts"], 1)
        self.assertEqual(summary["by_kind"].get("distance"), 1)

    def test_export_csv(self):
        self.store.add_alert("slouch", "坐直一点", self.ts)
        out = Path(self.tmp.name) / "alerts.csv"
        returned = self.store.export_alerts_csv(out)
        self.assertEqual(returned, out)
        text = out.read_text(encoding="utf-8-sig")
        self.assertIn("时间", text)
        self.assertIn("slouch", text)
        self.assertIn("坐直一点", text)


if __name__ == "__main__":
    unittest.main()
