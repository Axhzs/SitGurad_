"""Camera opening helpers with Windows-friendly fallbacks.

The routine also scores detected cameras by image contrast. This matters on
machines with virtual cameras (OBS, screen-capture tools, etc.) at index 0:
the real laptop webcam is selected when it produces a clearly usable image.
"""
from __future__ import annotations

import os

import cv2


def _open_index(idx: int, backends):
    for backend in backends:
        cap = None
        try:
            cap = cv2.VideoCapture(idx, backend)
            if not cap.isOpened():
                if cap is not None:
                    cap.release()
                continue
            # 640x480 gives ~30 fps on typical USB laptop cameras; 720p
            # often drops to ~10 fps because of USB bandwidth.
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            cap.set(cv2.CAP_PROP_FPS, 30)
            ok, frame = cap.read()
            if ok and frame is not None:
                return cap, frame
            cap.release()
        except Exception:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
    return None, None


def _frame_score(cap, first_frame=None) -> float:
    frames = []
    if first_frame is not None:
        frames.append(first_frame)
    for _ in range(2):
        ok, frame = cap.read()
        if ok and frame is not None:
            frames.append(frame)
    best = 0.0
    for frame in frames:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        mean = float(gray.mean())
        std = float(gray.std())
        # Reject a fully black / extremely dark frame, then use contrast as a
        # rough "is there a real scene here" signal.
        if mean < 5.0:
            continue
        best = max(best, std)
    return best


def open_camera(index: int = 0):
    """Open the preferred camera, trying a few indices/backends if needed.

    Returns (VideoCapture, actual_index). Raises RuntimeError when none work.
    """
    backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY] if os.name == "nt" else [cv2.CAP_ANY]
    candidates = [int(index)] + [i for i in range(0, 4) if i != int(index)]
    opened = []
    try:
        for idx in candidates:
            cap, frame = _open_index(idx, backends)
            if cap is None:
                continue
            score = _frame_score(cap, frame)
            opened.append((cap, idx, score))
            # Respect a configured camera immediately when it looks usable;
            # this avoids holding multiple device handles unnecessarily.
            if idx == candidates[0] and score >= 10.0:
                break
        if not opened:
            raise RuntimeError(
                "无法打开摄像头。请确认摄像头没有被其他程序占用，"
                "并尝试修改 config.json 中的 camera_index。"
            )
        best = max(opened, key=lambda item: item[2])
        for cap, _idx, _score in opened:
            if cap is not best[0]:
                try:
                    cap.release()
                except Exception:
                    pass
        return best[0], best[1]
    except Exception:
        for cap, _idx, _score in opened:
            try:
                cap.release()
            except Exception:
                pass
        raise
