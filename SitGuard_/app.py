"""SitGuard entry point.

Usage:
    python app.py                 # launch the desktop monitor
    python app.py --check-camera  # quick camera + MediaPipe smoke test
"""
from __future__ import annotations

import argparse
import os
import sys
import time

# Keep MediaPipe's C++ logs quieter before it is imported.
os.environ.setdefault("GLOG_minloglevel", "3")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")


def check_camera(camera_index: int, model_complexity: int) -> int:
    import cv2

    from sitguard.camera import open_camera
    from sitguard.vision import PoseTracker

    try:
        cap, used = open_camera(camera_index)
    except Exception as exc:
        print(f"[FAIL] {exc}")
        return 1
    tracker = PoseTracker(model_complexity)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Camera index {used}: {w}x{h}")
    valid = 0
    frames = 0
    try:
        for _ in range(60):
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            frames += 1
            frame = cv2.flip(frame, 1)
            metrics, _pose = tracker.process(frame)
            if metrics is not None:
                valid += 1
            time.sleep(0.02)
    finally:
        cap.release()
        tracker.close()
    print(f"Captured {frames} frames, complete upper-body metrics in {valid} frames.")
    if valid == 0:
        print("Camera works, but no complete upper-body pose was detected. "
              "Sit facing the camera with both ears and shoulders visible and try again.")
    else:
        print("Pose detection works.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="SitGuard - local posture reminder")
    parser.add_argument("--camera", type=int, default=None, help="camera index override")
    parser.add_argument("--config", default=None, help="path to config.json")
    parser.add_argument("--db", default=None, help="path to SQLite statistics database")
    parser.add_argument("--model-complexity", type=int, default=None, choices=[0, 1, 2])
    parser.add_argument("--check-camera", action="store_true", help="camera + pose smoke test, no UI")
    args = parser.parse_args(argv)

    from sitguard.config import AppConfig, DEFAULT_CONFIG_PATH

    config_path = args.config or str(DEFAULT_CONFIG_PATH)
    cfg = AppConfig.load(config_path)
    camera_index = args.camera if args.camera is not None else cfg.camera_index
    model_complexity = args.model_complexity if args.model_complexity is not None else cfg.pose_model_complexity

    if args.check_camera:
        return check_camera(camera_index, model_complexity)

    import tkinter as tk
    from tkinter import messagebox

    from sitguard.config import DEFAULT_DB_PATH
    from sitguard.splash import SplashScreen
    from sitguard.ui import SitGuardApp

    root = tk.Tk()
    root.withdraw()
    holder = {"app": None, "error": None}

    def after_splash() -> None:
        try:
            app = SitGuardApp(
                root,
                config_path=config_path,
                db_path=args.db or str(DEFAULT_DB_PATH),
                camera_index=camera_index,
            )
            holder["app"] = app
            account = app.camera_index_used
            if account != cfg.camera_index:
                cfg.camera_index = account
                cfg.save(config_path)
            root.deiconify()
            root.lift()
            root.focus_force()
        except Exception as exc:
            holder["error"] = exc
            root.withdraw()
            messagebox.showerror("SitGuard 启动失败", str(exc))
            root.destroy()

    SplashScreen(root, after_splash)
    root.mainloop()
    return 0 if holder["error"] is None else 1


if __name__ == "__main__":
    raise SystemExit(main())
