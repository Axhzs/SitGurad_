"""Configuration and persistent baselines for SitGuard."""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Optional

APP_NAME = "SitGuard"
APP_VERSION = "1.0.0"

# When frozen with PyInstaller, keep config/data next to the exe so the
# portable folder is self-contained. In normal source runs, use the repo root.
if getattr(sys, "frozen", False):
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "sitguard.db"


@dataclass
class Baseline:
    """User-specific upright posture baseline collected during calibration."""

    ear_distance: float
    upright_ratio: float
    tilt_ratio: float
    created_at: str = ""


# Fallback baseline used before the first calibration. These are deliberately
# conservative and only meant to make the app usable immediately; calibration is
# strongly recommended because camera placement and focal length vary.
DEFAULT_BASELINE = Baseline(ear_distance=0.16, upright_ratio=0.55, tilt_ratio=0.03)


@dataclass
class Thresholds:
    """All user-tunable thresholds live in one place."""

    # Distance: alert when ear distance (normalized by frame width) is more than
    # close_factor times the calibrated ear distance.
    close_factor: float = 1.20
    # Slouch: alert when ear-to-shoulder vertical distance / shoulder width
    # drops below slouch_factor times the calibrated upright ratio.
    slouch_factor: float = 0.85
    # Tilt: alert when |left ear y - right ear y| / shoulder width exceeds the
    # calibrated tilt ratio by tilt_offset.
    tilt_offset: float = 0.12
    # Seconds a bad posture must persist before showing an alert.
    bad_seconds: float = 2.0
    # Minimum seconds between two alerts of the same kind.
    alert_cooldown: float = 30.0
    # Continuous work reminder.
    break_minutes: float = 45.0
    # Consider the user to have taken a break after being away this long.
    away_minutes: float = 3.0
    # Duration of the calibration capture.
    calibration_seconds: float = 3.0


@dataclass
class AppConfig:
    camera_index: int = 0
    sound_enabled: bool = True
    pose_model_complexity: int = 1
    serial_port: str = ""
    thresholds: Thresholds = field(default_factory=Thresholds)
    baseline: Optional[Baseline] = None

    @property
    def effective_baseline(self) -> Baseline:
        return self.baseline or DEFAULT_BASELINE

    @property
    def calibrated(self) -> bool:
        return self.baseline is not None

    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: Path | str = DEFAULT_CONFIG_PATH) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: Path | str = DEFAULT_CONFIG_PATH) -> "AppConfig":
        path = Path(path)
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            return cls()

        cfg = cls()
        if isinstance(data.get("camera_index"), int):
            cfg.camera_index = int(data["camera_index"])
        if isinstance(data.get("sound_enabled"), bool):
            cfg.sound_enabled = bool(data["sound_enabled"])
        if isinstance(data.get("pose_model_complexity"), int):
            cfg.pose_model_complexity = max(0, min(2, int(data["pose_model_complexity"])))
        if isinstance(data.get("serial_port"), str):
            cfg.serial_port = data["serial_port"].strip()

        th_data = data.get("thresholds") or {}
        for f in fields(Thresholds):
            if f.name in th_data:
                try:
                    setattr(cfg.thresholds, f.name, float(th_data[f.name]))
                except (TypeError, ValueError):
                    pass

        b_data = data.get("baseline")
        if isinstance(b_data, dict):
            try:
                cfg.baseline = Baseline(
                    ear_distance=float(b_data["ear_distance"]),
                    upright_ratio=float(b_data["upright_ratio"]),
                    tilt_ratio=float(b_data["tilt_ratio"]),
                    created_at=str(b_data.get("created_at", "")),
                )
            except (KeyError, TypeError, ValueError):
                cfg.baseline = None
        return cfg
