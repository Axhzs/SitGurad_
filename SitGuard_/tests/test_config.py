"""Tests for config persistence (including UTF-8 BOM files)."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sitguard.config import AppConfig, Baseline  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        cfg = AppConfig()
        self.assertEqual(cfg.camera_index, 0)
        self.assertFalse(cfg.calibrated)
        self.assertEqual(cfg.thresholds.break_minutes, 45.0)

    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg = AppConfig(camera_index=1, sound_enabled=False, pose_model_complexity=2, serial_port="COM4")
            cfg.baseline = Baseline(0.12, 0.6, 0.03, "2026-12-27 10:00:00")
            cfg.thresholds.bad_seconds = 1.5
            cfg.save(path)
            loaded = AppConfig.load(path)
            self.assertEqual(loaded.camera_index, 1)
            self.assertFalse(loaded.sound_enabled)
            self.assertEqual(loaded.pose_model_complexity, 2)
            self.assertEqual(loaded.serial_port, "COM4")
            self.assertEqual(loaded.thresholds.bad_seconds, 1.5)
            self.assertTrue(loaded.calibrated)
            self.assertAlmostEqual(loaded.baseline.ear_distance, 0.12)

    def test_load_file_with_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text('{"camera_index": 1}', encoding="utf-8-sig")
            cfg = AppConfig.load(path)
            self.assertEqual(cfg.camera_index, 1)


if __name__ == "__main__":
    unittest.main()
