"""Pure-Python posture geometry, assessment and reminder state machine.

This module has no camera/MediaPipe dependency so the important logic can be
unit-tested on any machine.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Tuple

from .config import DEFAULT_BASELINE, Baseline, Thresholds

# MediaPipe Pose landmark indices that we actually use.
NOSE = 0
LEFT_EAR = 7
RIGHT_EAR = 8
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
KEY_LANDMARKS = (NOSE, LEFT_EAR, RIGHT_EAR, LEFT_SHOULDER, RIGHT_SHOULDER)

REASON_DISTANCE = "距离过近"
REASON_SLOUCH = "低头含胸"
REASON_TILT = "坐姿歪斜"

ALERT_MESSAGES = {
    "distance": "你离屏幕有点近，往后坐一点吧。",
    "slouch": "抬头挺胸，坐直一点～",
    "tilt": "肩膀放平，别歪着坐哦。",
    "break": "已经连续学习一段时间了，起来活动一下吧。",
}
ALERT_TITLES = {
    "distance": REASON_DISTANCE,
    "slouch": REASON_SLOUCH,
    "tilt": REASON_TILT,
    "break": "该休息了",
}


@dataclass(frozen=True)
class LandmarkMetrics:
    """Distance/scale-normalized metrics from one posed frame."""

    ear_distance_norm: float
    ear_shoulder_ratio: float
    ear_tilt_ratio: float
    shoulder_width_px: float
    visibility: float = 1.0


def compute_metrics(
    landmarks: Mapping[int, Tuple[float, float, float]],
    frame_width: int,
    frame_height: int,
) -> Optional[LandmarkMetrics]:
    """Convert normalized MediaPipe landmarks into posture metrics.

    `landmarks` maps landmark index -> (x, y, visibility), where x/y are
    normalized to the frame size. Returns None when key upper-body landmarks
    are missing or unreliable.
    """
    if frame_width <= 0 or frame_height <= 0:
        return None
    pts: Dict[int, Tuple[float, float, float]] = {}
    for idx in (LEFT_EAR, RIGHT_EAR, LEFT_SHOULDER, RIGHT_SHOULDER):
        lm = landmarks.get(idx)
        if lm is None or len(lm) < 3:
            return None
        x, y, vis = float(lm[0]), float(lm[1]), float(lm[2])
        if vis < 0.55:
            return None
        pts[idx] = (x * frame_width, y * frame_height, vis)

    lx, ly, lvis = pts[LEFT_EAR]
    rx, ry, rvis = pts[RIGHT_EAR]
    lsx, lsy, _ = pts[LEFT_SHOULDER]
    rsx, rsy, _ = pts[RIGHT_SHOULDER]

    shoulder_width = math.hypot(rsx - lsx, rsy - lsy)
    if shoulder_width < 5.0:
        return None
    ear_dist_px = math.hypot(rx - lx, ry - ly)
    ear_mid_y = (ly + ry) / 2.0
    shoulder_mid_y = (lsy + rsy) / 2.0
    upright_ratio = (shoulder_mid_y - ear_mid_y) / shoulder_width
    tilt_ratio = abs(ly - ry) / shoulder_width
    return LandmarkMetrics(
        ear_distance_norm=ear_dist_px / frame_width,
        ear_shoulder_ratio=upright_ratio,
        ear_tilt_ratio=tilt_ratio,
        shoulder_width_px=shoulder_width,
        visibility=min(lvis, rvis),
    )


@dataclass
class Assessment:
    too_close: bool = False
    slouching: bool = False
    tilting: bool = False
    reasons: List[str] = field(default_factory=list)

    @property
    def is_bad(self) -> bool:
        return self.too_close or self.slouching or self.tilting

    @property
    def flags(self) -> Dict[str, bool]:
        return {
            "distance": self.too_close,
            "slouch": self.slouching,
            "tilt": self.tilting,
        }


def assess_posture(
    metrics: LandmarkMetrics,
    thresholds: Thresholds,
    baseline: Optional[Baseline] = None,
) -> Assessment:
    """Compare live metrics with the (calibrated or default) baseline."""
    baseline = baseline or DEFAULT_BASELINE
    result = Assessment()

    if metrics.ear_distance_norm > baseline.ear_distance * thresholds.close_factor:
        result.too_close = True
        result.reasons.append(REASON_DISTANCE)

    if metrics.ear_shoulder_ratio < baseline.upright_ratio * thresholds.slouch_factor:
        result.slouching = True
        result.reasons.append(REASON_SLOUCH)

    if metrics.ear_tilt_ratio > baseline.tilt_ratio + thresholds.tilt_offset:
        result.tilting = True
        result.reasons.append(REASON_TILT)

    return result


class CalibrationCollector:
    """Collects a few seconds of upright samples and builds a robust baseline."""

    def __init__(self, seconds: float, started_at: float):
        self.seconds = max(0.5, float(seconds))
        self.started_at = started_at
        self.samples: List[LandmarkMetrics] = []

    def add(self, metrics: Optional[LandmarkMetrics]) -> None:
        if metrics is not None:
            self.samples.append(metrics)

    def elapsed(self, now: float) -> float:
        return max(0.0, now - self.started_at)

    def ready(self, now: float) -> bool:
        return self.elapsed(now) >= self.seconds and len(self.samples) >= 5

    def build_baseline(self, created_at: str = "") -> Optional[Baseline]:
        if len(self.samples) < 5:
            return None
        ear = statistics.median(s.ear_distance_norm for s in self.samples)
        upright = statistics.median(s.ear_shoulder_ratio for s in self.samples)
        tilt = statistics.median(s.ear_tilt_ratio for s in self.samples)
        if ear <= 0.01 or upright <= 0.05:
            return None
        return Baseline(
            ear_distance=round(ear, 4),
            upright_ratio=round(upright, 4),
            tilt_ratio=round(tilt, 4),
            created_at=created_at,
        )


@dataclass
class AlertEvent:
    kind: str
    message: str
    timestamp: float

    @property
    def title(self) -> str:
        return ALERT_TITLES.get(self.kind, self.kind)


@dataclass
class MonitorStatus:
    valid: bool
    assessment: Optional[Assessment]
    alerts: List[AlertEvent]
    work_seconds: float
    session_seconds: float
    bad_elapsed: Dict[str, float]
    break_sent: bool


class PostureMonitor:
    """State machine that debounces posture flags and handles break reminders.

    Time is passed in explicitly (seconds, usually `time.monotonic()`), which
    makes the logic deterministic and easy to test.
    """

    def __init__(
        self,
        thresholds: Thresholds,
        baseline: Optional[Baseline] = None,
        now: Optional[float] = None,
    ):
        self.thresholds = thresholds
        self.baseline = baseline
        self._last_t: Optional[float] = None
        self.session_seconds = 0.0
        self.work_seconds = 0.0
        self._bad_since: Dict[str, float] = {}
        self._last_alert_at: Dict[str, float] = {}
        self._last_face_t: Optional[float] = None
        self._break_sent = False
        if now is not None:
            self._last_t = now

    def reset_work(self, now: Optional[float] = None) -> None:
        """Reset the continuous-work timer (user has taken a short break)."""
        self.work_seconds = 0.0
        self._break_sent = False
        self._bad_since.clear()
        if now is not None:
            self._last_face_t = now

    def update(self, now: float, metrics: Optional[LandmarkMetrics]) -> MonitorStatus:
        if self._last_t is None:
            dt = 0.0
        else:
            # Clamp dt so a paused/blocked UI or calibration cannot inject a
            # huge jump into the counters.
            dt = max(0.0, min(2.0, now - self._last_t))
        self._last_t = now
        self.session_seconds += dt

        alerts: List[AlertEvent] = []
        assessment: Optional[Assessment] = None

        if metrics is None:
            self._bad_since.clear()
            if (
                self._last_face_t is not None
                and now - self._last_face_t >= self.thresholds.away_minutes * 60.0
            ):
                self.work_seconds = 0.0
                self._break_sent = False
            return MonitorStatus(
                valid=False,
                assessment=None,
                alerts=alerts,
                work_seconds=self.work_seconds,
                session_seconds=self.session_seconds,
                bad_elapsed={},
                break_sent=self._break_sent,
            )

        # A valid upper-body pose is visible.
        self._last_face_t = now
        self.work_seconds += dt
        assessment = assess_posture(metrics, self.thresholds, self.baseline)

        for kind, is_bad in assessment.flags.items():
            if is_bad:
                since = self._bad_since.setdefault(kind, now)
                elapsed = now - since
                last = self._last_alert_at.get(kind)
                if (
                    elapsed >= self.thresholds.bad_seconds
                    and (last is None or now - last >= self.thresholds.alert_cooldown)
                ):
                    alerts.append(
                        AlertEvent(kind, ALERT_MESSAGES[kind], now)
                    )
                    self._last_alert_at[kind] = now
            else:
                self._bad_since.pop(kind, None)

        if (
            self.work_seconds >= self.thresholds.break_minutes * 60.0
            and not self._break_sent
        ):
            alerts.append(AlertEvent("break", ALERT_MESSAGES["break"], now))
            self._break_sent = True

        bad_elapsed = {k: now - v for k, v in self._bad_since.items() if now >= v}
        return MonitorStatus(
            valid=True,
            assessment=assessment,
            alerts=alerts,
            work_seconds=self.work_seconds,
            session_seconds=self.session_seconds,
            bad_elapsed=bad_elapsed,
            break_sent=self._break_sent,
        )


def format_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"
