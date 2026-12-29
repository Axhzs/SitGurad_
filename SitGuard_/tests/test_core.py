"""Unit tests for pure-Python core logic (no camera needed)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sitguard.config import Baseline, Thresholds  # noqa: E402
from sitguard.core import (  # noqa: E402
    CalibrationCollector,
    LandmarkMetrics,
    PostureMonitor,
    assess_posture,
    compute_metrics,
)


def lm(x, y, vis=1.0):
    return (x, y, vis)


def sample_landmarks(
    ear_gap=0.12,
    shoulder_gap=0.35,
    shoulder_y=0.65,
    ear_y=0.28,
    ear_tilt=0.0,
):
    """Return normalized landmarks with both ears and shoulders visible."""
    return {
        0: lm(0.50, 0.35),
        7: lm(0.50 - ear_gap / 2, ear_y + ear_tilt / 2),
        8: lm(0.50 + ear_gap / 2, ear_y - ear_tilt / 2),
        11: lm(0.50 - shoulder_gap / 2, shoulder_y),
        12: lm(0.50 + shoulder_gap / 2, shoulder_y),
    }


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.thresholds = Thresholds(bad_seconds=1.0, alert_cooldown=5.0, break_minutes=0.1)
        self.baseline = Baseline(ear_distance=0.12, upright_ratio=0.60, tilt_ratio=0.02)

    def test_compute_metrics(self):
        m = compute_metrics(sample_landmarks(), 1280, 720)
        self.assertIsNotNone(m)
        self.assertAlmostEqual(m.ear_distance_norm, 0.12, places=3)
        # shoulders are ~0.37*720 px apart; ears are above shoulders
        self.assertGreater(m.ear_shoulder_ratio, 0.0)
        self.assertAlmostEqual(m.ear_tilt_ratio, 0.0, places=3)

    def test_missing_or_low_visibility_returns_none(self):
        base = sample_landmarks()
        bad = dict(base)
        bad[7] = lm(0.4, 0.3, 0.2)
        self.assertIsNone(compute_metrics(bad, 1280, 720))
        bad2 = {k: v for k, v in base.items() if k != 11}
        self.assertIsNone(compute_metrics(bad2, 1280, 720))

    def test_detects_too_close_slouch_and_tilt(self):
        # too close: ear distance 0.16 > 0.12 * 1.2 = 0.144
        a = assess_posture(LandmarkMetrics(0.16, 0.60, 0.02, 200), self.thresholds, self.baseline)
        self.assertTrue(a.too_close)
        # slouch: vertical ratio 0.45 < 0.6*0.85=0.51
        b = assess_posture(LandmarkMetrics(0.12, 0.45, 0.02, 200), self.thresholds, self.baseline)
        self.assertTrue(a.slouching is False and b.slouching)
        # tilt: 0.20 > 0.02 + 0.12
        c = assess_posture(LandmarkMetrics(0.12, 0.60, 0.20, 200), self.thresholds, self.baseline)
        self.assertTrue(c.tilting)

    def test_good_posture_has_no_alerts(self):
        m = LandmarkMetrics(0.12, 0.60, 0.02, 200)
        mon = PostureMonitor(self.thresholds, self.baseline, now=0.0)
        status = mon.update(1.0, m)
        self.assertTrue(status.valid)
        self.assertFalse(status.assessment.is_bad)
        self.assertEqual(status.alerts, [])

    def test_debounce_and_cooldown(self):
        mon = PostureMonitor(self.thresholds, self.baseline, now=0.0)
        bad = LandmarkMetrics(0.16, 0.60, 0.02, 200)  # too close only

        # Start the bad timer at 0.5; it must persist for bad_seconds=1.0.
        s1 = mon.update(0.5, bad)
        self.assertEqual(s1.alerts, [])
        s2 = mon.update(1.5, bad)
        self.assertEqual(len(s2.alerts), 1)
        self.assertEqual(s2.alerts[0].kind, "distance")

        # Still bad but inside 5s cooldown -> no alert.
        s3 = mon.update(2.0, bad)
        self.assertEqual(s3.alerts, [])

        # After cooldown, alert fires again.
        s4 = mon.update(6.5, bad)
        self.assertEqual(len(s4.alerts), 1)

        # Good posture clears the bad timer.
        good = LandmarkMetrics(0.12, 0.60, 0.02, 200)
        s5 = mon.update(7.0, good)
        self.assertEqual(s5.alerts, [])

    def test_break_reminder_fires_once(self):
        mon = PostureMonitor(self.thresholds, self.baseline, now=0.0)
        good = LandmarkMetrics(0.12, 0.60, 0.02, 200)
        alerts = []
        # 0.1 min = 6s; delta is clamped to 2s per update.
        for t in [2, 4, 6, 7, 8, 10]:
            alerts.extend(mon.update(float(t), good).alerts)
        kinds = [a.kind for a in alerts]
        self.assertIn("break", kinds)
        self.assertEqual(kinds.count("break"), 1)

    def test_break_timer_resets_after_long_absence(self):
        mon = PostureMonitor(self.thresholds, self.baseline, now=0.0)
        good = LandmarkMetrics(0.12, 0.60, 0.02, 200)
        mon.update(1.0, good)
        # Threshold away_minutes default = 3 min; simulate being away >3 min.
        mon.update(300.0, None)
        self.assertEqual(mon.work_seconds, 0.0)

    def test_calibration_collector(self):
        c = CalibrationCollector(seconds=3.0, started_at=0.0)
        m = LandmarkMetrics(0.12, 0.60, 0.02, 200)
        for _ in range(5):
            c.add(m)
        self.assertFalse(c.ready(1.0))
        self.assertTrue(c.ready(3.0))
        b = c.build_baseline("now")
        self.assertIsNotNone(b)
        self.assertAlmostEqual(b.ear_distance, 0.12)
        self.assertAlmostEqual(b.upright_ratio, 0.60)
        self.assertFalse(CalibrationCollector(3.0, 0.0).ready(10.0))


if __name__ == "__main__":
    unittest.main()
