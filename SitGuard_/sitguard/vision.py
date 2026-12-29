"""MediaPipe Pose wrapper and lightweight skeleton overlay."""
from __future__ import annotations

import cv2
import mediapipe as mp

from .core import KEY_LANDMARKS, LandmarkMetrics, compute_metrics

# Only upper-body connections needed for posture feedback.
CONNECTIONS = [
    (7, 8),
    (7, 11),
    (8, 12),
    (11, 12),
    (7, 2),
    (8, 5),
]


class PoseTracker:
    def __init__(self, model_complexity: int = 0):
        self._pose = mp.solutions.pose.Pose(
            static_image_mode=False,
            model_complexity=int(model_complexity),
            smooth_landmarks=True,
            enable_segmentation=False,
            min_detection_confidence=0.45,
            min_tracking_confidence=0.45,
        )

    def process(self, frame_bgr):
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        result = self._pose.process(rgb)
        if result.pose_landmarks is None:
            return None, None
        h, w = frame_bgr.shape[:2]
        landmarks = {
            i: (lm.x, lm.y, lm.visibility)
            for i, lm in enumerate(result.pose_landmarks.landmark)
        }
        metrics: LandmarkMetrics | None = compute_metrics(landmarks, w, h)
        return metrics, result.pose_landmarks

    def close(self) -> None:
        try:
            self._pose.close()
        except Exception:
            pass


def draw_pose_overlay(frame, pose_landmarks, headline: str = "", color=(0, 220, 0)):
    """Draw upper-body skeleton and a small ASCII status line on a BGR frame."""
    if pose_landmarks is not None:
        h, w = frame.shape[:2]
        pts = {}
        for i, lm in enumerate(pose_landmarks.landmark):
            pts[i] = (int(lm.x * w), int(lm.y * h), lm.visibility)
        for a, b in CONNECTIONS:
            if a in pts and b in pts and pts[a][2] > 0.45 and pts[b][2] > 0.45:
                cv2.line(frame, pts[a][:2], pts[b][:2], color, 2, cv2.LINE_AA)
        for idx in KEY_LANDMARKS:
            if idx in pts and pts[idx][2] > 0.45:
                cv2.circle(frame, pts[idx][:2], 5, color, -1, cv2.LINE_AA)
    if headline:
        cv2.putText(
            frame,
            headline,
            (24, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            color,
            2,
            cv2.LINE_AA,
        )
    return frame
