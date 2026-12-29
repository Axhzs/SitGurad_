"""Tkinter desktop UI for SitGuard."""
from __future__ import annotations

import os
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image, ImageTk

from .alarms import play_alert
from .camera import open_camera
from .config import (
    APP_NAME,
    APP_VERSION,
    DEFAULT_CONFIG_PATH,
    DEFAULT_DB_PATH,
    AppConfig,
)
from .core import (
    AlertEvent,
    CalibrationCollector,
    LandmarkMetrics,
    MonitorStatus,
    PostureMonitor,
    format_duration,
)
from .hardware import (
    HardwareLink,
    MASK_BREAK,
    MASK_DISTANCE,
    MASK_SLOUCH,
    MASK_TILT,
)
from .storage import StatsStore
from .vision import PoseTracker, draw_pose_overlay

VIDEO_W, VIDEO_H = 720, 540

# Colors
BG = "#eef2f7"
CARD_BG = "#ffffff"
BORDER = "#dbe3ee"
TEXT = "#0f172a"
MUTED = "#64748b"
GREEN = "#0f766e"
ORANGE = "#c2410c"
RED = "#b91c1c"
BLUE = "#2563eb"
SLATE = "#475569"


def _font_family() -> str:
    if os.name == "nt":
        return "Microsoft YaHei UI"
    if os.name == "darwin":
        return "PingFang SC"
    return "TkDefaultFont"


class SitGuardApp:
    def __init__(
        self,
        root: tk.Tk,
        config_path: Path | str = DEFAULT_CONFIG_PATH,
        db_path: Path | str = DEFAULT_DB_PATH,
        camera_index: int | None = None,
    ):
        self.root = root
        self.font = _font_family()
        self.config_path = Path(config_path)
        self.config = AppConfig.load(self.config_path)
        if camera_index is not None:
            self.config.camera_index = int(camera_index)

        self.store = StatsStore(db_path)
        self.tracker = PoseTracker(self.config.pose_model_complexity)
        self.cap, self.camera_index_used = open_camera(self.config.camera_index)

        now = time.monotonic()
        self.monitor = PostureMonitor(self.config.thresholds, self.config.baseline, now=now)
        self.paused = False
        self.calibrator: CalibrationCollector | None = None
        self._closing = False

        self.session_start_mono = now
        self.session_id: int | None = self.store.start_session(time.time())
        self.session_alert_count = 0
        self._last_flush = now
        self._last_stats_refresh = 0.0
        self._last_alert_text = "暂无提醒"
        self._stats_summary = self.store.today_summary(time.time())

        self._build_ui()
        self.hardware = HardwareLink(
            self.config.serial_port,
            on_button=self._on_hardware_button,
        )
        self._hw_connected_previous = False
        self._refresh_hardware_label()
        self._update_calibration_label()
        self._refresh_today_labels()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(30, self._tick)

    # ---------------------------------------------------------------------- UI
    def _card(self, parent, title: str) -> tk.Frame:
        outer = tk.Frame(
            parent,
            bg=CARD_BG,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        outer.pack(fill="x", pady=(0, 10))
        tk.Label(
            outer,
            text=title,
            bg=CARD_BG,
            fg=MUTED,
            font=(self.font, 10, "bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 2))
        content = tk.Frame(outer, bg=CARD_BG)
        content.pack(fill="x", padx=14, pady=(0, 12))
        return content

    def _build_ui(self) -> None:
        root = self.root
        root.title(f"{APP_NAME} {APP_VERSION} · 本地坐姿与用眼守护")
        root.geometry("1180x780")
        root.minsize(1100, 740)
        root.configure(bg=BG)

        bottom = tk.Frame(root, bg="#e2e8f0", height=28)
        bottom.pack(side="bottom", fill="x")
        self.hw_label = tk.Label(
            bottom,
            text="硬件：未配置",
            bg="#e2e8f0",
            fg=MUTED,
            font=(self.font, 9),
            anchor="e",
        )
        self.hw_label.pack(side="right", padx=(6, 14), pady=4)
        tk.Label(
            bottom,
            text="隐私说明：所有识别在本机完成，只统计骨骼关键点与提醒次数，不保存、不上传摄像头画面。",
            bg="#e2e8f0",
            fg=SLATE,
            font=(self.font, 9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True, padx=14, pady=4)

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=14, pady=(16, 8))

        left = tk.Frame(body, bg=BG)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(body, bg=BG, width=372)
        right.pack(side="left", fill="y", padx=(14, 0))
        right.pack_propagate(False)

        # Video area
        video_wrap = tk.Frame(left, bg="#020617", highlightbackground="#cbd5e1", highlightthickness=1)
        video_wrap.pack(anchor="n")
        self.video_label = tk.Label(
            video_wrap,
            bg="#020617",
            fg="#cbd5e1",
            text="正在启动摄像头…",
            font=(self.font, 14),
        )
        self.video_label.pack()

        controls = tk.Frame(left, bg=BG)
        controls.pack(fill="x", pady=(10, 0))
        self.calib_btn = tk.Button(
            controls,
            text="校准坐姿",
            command=self.start_calibration,
            bg=BLUE,
            fg="white",
            activebackground="#1d4ed8",
            activeforeground="white",
            relief="flat",
            padx=14,
            pady=7,
            font=(self.font, 10, "bold"),
            cursor="hand2",
        )
        self.calib_btn.pack(side="left")

        self.pause_btn = tk.Button(
            controls,
            text="暂停监控",
            command=self.toggle_pause,
            bg="#e2e8f0",
            fg=TEXT,
            activebackground="#cbd5e1",
            relief="flat",
            padx=14,
            pady=7,
            font=(self.font, 10),
            cursor="hand2",
        )
        self.pause_btn.pack(side="left", padx=(8, 0))

        self.reset_btn = tk.Button(
            controls,
            text="重置计时",
            command=self.reset_work_timer,
            bg="#e2e8f0",
            fg=TEXT,
            activebackground="#cbd5e1",
            relief="flat",
            padx=14,
            pady=7,
            font=(self.font, 10),
            cursor="hand2",
        )
        self.reset_btn.pack(side="left", padx=(8, 0))

        self.sound_var = tk.BooleanVar(value=self.config.sound_enabled)
        tk.Checkbutton(
            controls,
            text="声音提醒",
            variable=self.sound_var,
            command=self._on_sound_toggle,
            bg=BG,
            fg=SLATE,
            activebackground=BG,
            font=(self.font, 10),
        ).pack(side="left", padx=(12, 0))

        tips = self._card(left, "使用小贴士")
        tk.Label(
            tips,
            text=(
                "① 首次使用先点“校准坐姿”，保持自然坐姿 3 秒。\n"
                "② 保持双耳双肩入镜；阈值可在 config.json 中调整。"
            ),
            bg=CARD_BG,
            fg=SLATE,
            font=(self.font, 9),
            anchor="w",
            justify="left",
        ).pack(fill="x")

        # Right column cards
        c = self._card(right, "当前状态")
        self.status_label = tk.Label(
            c, text="启动中…", bg=CARD_BG, fg=GREEN, font=(self.font, 18, "bold"), anchor="w"
        )
        self.status_label.pack(fill="x")
        self.detail_label = tk.Label(
            c,
            text="正在打开摄像头…",
            bg=CARD_BG,
            fg=SLATE,
            font=(self.font, 10),
            anchor="w",
            justify="left",
            wraplength=330,
        )
        self.detail_label.pack(fill="x", pady=(4, 0))
        self.metrics_label = tk.Label(
            c,
            text="耳距 -- · 竖直比 -- · 倾斜比 --",
            bg=CARD_BG,
            fg="#94a3b8",
            font=(self.font, 9),
            anchor="w",
            justify="left",
            wraplength=330,
        )
        self.metrics_label.pack(fill="x", pady=(6, 0))

        c = self._card(right, "连续学习")
        self.work_var = tk.StringVar(value="00:00 / 45:00")
        tk.Label(
            c, textvariable=self.work_var, bg=CARD_BG, fg=TEXT, font=(self.font, 11, "bold"), anchor="w"
        ).pack(fill="x")
        self.work_progress = tk.DoubleVar(value=0.0)
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Sit.Horizontal.TProgressbar", troughcolor="#e2e8f0", background=BLUE, thickness=10)
        ttk.Progressbar(
            c,
            variable=self.work_progress,
            maximum=100,
            mode="determinate",
            style="Sit.Horizontal.TProgressbar",
            length=300,
        ).pack(fill="x", pady=(8, 0))

        c = self._card(right, "今日统计")
        self.today_label = tk.Label(
            c, text="今日监测 00:00 · 提醒 0 次", bg=CARD_BG, fg=TEXT, font=(self.font, 10, "bold"), anchor="w"
        )
        self.today_label.pack(fill="x")
        self.today_detail = tk.Label(
            c,
            text="",
            bg=CARD_BG,
            fg=SLATE,
            font=(self.font, 9),
            anchor="w",
            justify="left",
            wraplength=330,
        )
        self.today_detail.pack(fill="x", pady=(3, 0))
        tk.Button(
            c,
            text="导出提醒记录 CSV",
            command=self.export_csv,
            bg="#e2e8f0",
            fg=TEXT,
            activebackground="#cbd5e1",
            relief="flat",
            padx=10,
            pady=4,
            font=(self.font, 9),
            cursor="hand2",
        ).pack(anchor="w", pady=(8, 0))

        c = self._card(right, "坐姿基线")
        self.calib_label = tk.Label(
            c,
            text="未校准",
            bg=CARD_BG,
            fg=SLATE,
            font=(self.font, 9),
            anchor="w",
            justify="left",
            wraplength=330,
        )
        self.calib_label.pack(fill="x")
        tk.Label(
            c,
            text="提示：保持自然坐姿，让肩膀和双耳完整入镜，点击“校准坐姿”采集 3 秒。",
            bg=CARD_BG,
            fg=MUTED,
            font=(self.font, 9),
            anchor="w",
            justify="left",
            wraplength=330,
        ).pack(fill="x", pady=(4, 0))

        c = self._card(right, "最近提醒")
        self.last_alert_label = tk.Label(
            c,
            text=self._last_alert_text,
            bg=CARD_BG,
            fg=SLATE,
            font=(self.font, 9),
            anchor="w",
            justify="left",
            wraplength=330,
        )
        self.last_alert_label.pack(fill="x")

    # ------------------------------------------------------------------ helpers
    def _set_status(self, text: str, color: str, detail: str) -> None:
        self.status_label.config(text=text, fg=color)
        self.detail_label.config(text=detail)

    def _update_metrics(self, metrics: LandmarkMetrics | None) -> None:
        if metrics is None:
            self.metrics_label.config(text="耳距 -- · 竖直比 -- · 倾斜比 --")
            return
        self.metrics_label.config(
            text=(
                f"耳距 {metrics.ear_distance_norm:.3f} · "
                f"竖直比 {metrics.ear_shoulder_ratio:.3f} · "
                f"倾斜比 {metrics.ear_tilt_ratio:.3f}"
            )
        )

    def _update_calibration_label(self) -> None:
        if self.config.calibrated:
            b = self.config.baseline
            self.calib_label.config(
                text=(
                    f"已校准（{b.created_at or '—'}）\n"
                    f"耳距 {b.ear_distance:.3f} · 竖直比 {b.upright_ratio:.3f} · "
                    f"倾斜 {b.tilt_ratio:.3f}"
                )
            )
        else:
            self.calib_label.config(text="未校准（当前使用默认参数，建议先校准）")

    def _refresh_today_labels(self) -> None:
        s = self._stats_summary
        self.today_label.config(
            text=f"今日监测 {format_duration(s['seconds'])} · 提醒 {s['alerts']} 次"
        )
        by = s.get("by_kind", {})
        names = {
            "distance": "距离",
            "slouch": "低头",
            "tilt": "歪斜",
            "break": "休息",
        }
        detail = " · ".join(f"{names.get(k, k)} {by[k]}" for k in ("distance", "slouch", "tilt", "break") if by.get(k))
        self.today_detail.config(text=detail or "今天还没有需要提醒的情况")

    def _refresh_stats(self, now_mono: float, force: bool = False) -> None:
        if self.session_id is not None:
            if force or now_mono - self._last_flush >= 2.0:
                elapsed = max(0.0, now_mono - self.session_start_mono)
                self.store.update_session(self.session_id, elapsed, self.session_alert_count)
                self._last_flush = now_mono
        if force or time.time() - self._last_stats_refresh >= 1.0:
            self._stats_summary = self.store.today_summary(time.time())
            self._last_stats_refresh = time.time()
            self._refresh_today_labels()

    def _finish_session(self, now_mono: float) -> None:
        if self.session_id is None:
            return
        elapsed = max(0.0, now_mono - self.session_start_mono)
        self.store.finish_session(self.session_id, time.time(), elapsed, self.session_alert_count)
        self.session_id = None

    # --------------------------------------------------------------- hardware
    def _refresh_hardware_label(self) -> None:
        if self.hardware.connected:
            color = GREEN
        elif not self.hardware.configured or self.hardware.status_text.endswith("未配置"):
            color = MUTED
        else:
            color = ORANGE
        self.hw_label.config(text=self.hardware.status_text, fg=color)

    def _poll_hardware(self) -> None:
        was_connected = self._hw_connected_previous
        self.hardware.poll()
        connected = self.hardware.connected
        if connected and not was_connected:
            self.hardware.set_paused(self.paused, force=True)
            self.hardware.set_mask(0, force=True)
        self._hw_connected_previous = connected
        self._refresh_hardware_label()

    def _on_hardware_button(self, paused: bool) -> None:
        if self._closing:
            return
        if bool(paused) != bool(self.paused):
            self.toggle_pause()

    def _hardware_mask(self, status: MonitorStatus) -> int:
        if not status.valid or status.assessment is None:
            return 0
        mask = 0
        a = status.assessment
        bad_seconds = self.config.thresholds.bad_seconds
        if a.too_close and status.bad_elapsed.get("distance", 0.0) >= bad_seconds:
            mask |= MASK_DISTANCE
        if a.slouching and status.bad_elapsed.get("slouch", 0.0) >= bad_seconds:
            mask |= MASK_SLOUCH
        if a.tilting and status.bad_elapsed.get("tilt", 0.0) >= bad_seconds:
            mask |= MASK_TILT
        if status.break_sent:
            mask |= MASK_BREAK
        return mask

    # ------------------------------------------------------------------ actions
    def _on_sound_toggle(self) -> None:
        self.config.sound_enabled = bool(self.sound_var.get())
        self.config.save(self.config_path)

    def start_calibration(self) -> None:
        if self.paused:
            messagebox.showinfo(APP_NAME, "监控已暂停，请先点击“继续监控”再进行校准。")
            return
        self.calibrator = CalibrationCollector(self.config.thresholds.calibration_seconds, time.monotonic())
        self.calib_btn.config(state="disabled")
        self._last_alert_text = "正在校准，保持自然坐姿…"
        self.last_alert_label.config(text=self._last_alert_text)
        self.hardware.set_mask(0, force=True)

    def _maybe_finish_calibration(self, now: float) -> None:
        if self.calibrator is None:
            return
        elapsed = self.calibrator.elapsed(now)
        if self.calibrator.ready(now):
            created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            baseline = self.calibrator.build_baseline(created)
            self.calibrator = None
            self.calib_btn.config(state="normal")
            if baseline is None:
                self._set_status("校准失败", RED, "没有采集到稳定的肩部/耳部关键点，请调整坐姿后重试。")
                return
            self.config.baseline = baseline
            self.config.save(self.config_path)
            self.monitor = PostureMonitor(self.config.thresholds, baseline, now=now)
            self._update_calibration_label()
            self._set_status("坐姿良好", GREEN, "校准完成，已建立你的个人坐姿基线。")
        elif elapsed > self.config.thresholds.calibration_seconds + 8.0 and not self.calibrator.ready(now):
            self.calibrator = None
            self.calib_btn.config(state="normal")
            self._set_status(
                "校准失败",
                RED,
                "没有检测到完整的双耳和双肩。请确认人和肩膀都在画面里，再点一次“校准坐姿”。",
            )

    def toggle_pause(self) -> None:
        now = time.monotonic()
        if not self.paused:
            self.paused = True
            self.calibrator = None
            self.calib_btn.config(state="normal")
            self._finish_session(now)
            self.pause_btn.config(text="继续监控")
            self._set_status("已暂停", "#64748b", "监控已暂停，点击“继续监控”恢复。")
            self._refresh_stats(now, force=True)
        else:
            self.paused = False
            self.pause_btn.config(text="暂停监控")
            self.monitor = PostureMonitor(self.config.thresholds, self.config.baseline, now=now)
            self.session_start_mono = now
            self.session_id = self.store.start_session(time.time())
            self.session_alert_count = 0
            self._last_flush = now
            self._set_status("准备中…", SLATE, "正在重新读取摄像头…")

        self.hardware.set_paused(self.paused)
        if not self.paused:
            self.hardware.set_mask(0, force=True)

    def reset_work_timer(self) -> None:
        self.monitor.reset_work(time.monotonic())
        self.work_progress.set(0.0)
        self._last_alert_text = "学习计时已重置，继续加油！"
        self.last_alert_label.config(text=self._last_alert_text)

    def export_csv(self) -> None:
        default = f"sitguard_alerts_{datetime.now().strftime('%Y%m%d')}.csv"
        path = filedialog.asksaveasfilename(
            title="导出提醒记录",
            defaultextension=".csv",
            initialfile=default,
            filetypes=[("CSV 文件", "*.csv")],
        )
        if not path:
            return
        out = self.store.export_alerts_csv(path)
        messagebox.showinfo(APP_NAME, f"已导出提醒记录：\n{out}")

    # -------------------------------------------------------------------- loop
    def _tick(self) -> None:
        if self._closing:
            return

        self._poll_hardware()
        if self._closing:
            return
        if self.paused:
            self.root.after(120, self._tick)
            return

        now = time.monotonic()
        ok, frame = self.cap.read()
        if not ok or frame is None:
            self._set_status("摄像头读取失败", RED, "请检查摄像头是否被其他程序占用。")
            self.hardware.set_mask(0)
            self.root.after(500, self._tick)
            return

        frame = cv2.flip(frame, 1)
        metrics, pose_landmarks = self.tracker.process(frame)

        if self.calibrator is not None:
            self.calibrator.add(metrics)
            elapsed = self.calibrator.elapsed(now)
            remaining = max(0.0, self.config.thresholds.calibration_seconds - elapsed)
            self._update_metrics(metrics)
            self._set_status(
                "校准中…",
                BLUE,
                f"保持自然坐姿，还需 {remaining:.1f} 秒（检测到 {len(self.calibrator.samples)} 帧）。",
            )
            self._maybe_finish_calibration(now)
            draw_pose_overlay(frame, pose_landmarks, "CALIBRATING...", (255, 180, 0))
            self._show_frame(frame)
            self._refresh_stats(now)
            self.hardware.set_mask(0)
            self.root.after(20, self._tick)
            return

        status = self.monitor.update(now, metrics)
        self._update_metrics(metrics)
        self._handle_status(status)
        for alert in status.alerts:
            self._on_alert(alert, now)
        self.hardware.set_mask(self._hardware_mask(status))

        target = self.config.thresholds.break_minutes * 60.0
        self.work_progress.set(min(100.0, status.work_seconds / target * 100.0) if target > 0 else 0.0)
        self.work_var.set(
            f"{format_duration(status.work_seconds)} / {format_duration(target)}"
        )

        if status.assessment is not None and status.assessment.is_bad:
            parts = []
            if status.assessment.too_close:
                parts.append("DISTANCE")
            if status.assessment.slouching:
                parts.append("SLOUCH")
            if status.assessment.tilting:
                parts.append("TILT")
            headline = "CHECK: " + " / ".join(parts)
            color = (0, 140, 255)
        elif status.break_sent:
            headline = "TIME FOR A BREAK"
            color = (0, 140, 255)
        elif status.valid:
            headline = "POSTURE OK"
            color = (0, 200, 120)
        else:
            headline = "NO UPPER-BODY POSE"
            color = (180, 180, 180)
        draw_pose_overlay(frame, pose_landmarks, headline, color)
        self._show_frame(frame)
        self._refresh_stats(now)
        self.root.after(20, self._tick)

    def _handle_status(self, status: MonitorStatus) -> None:
        if not status.valid:
            self._set_status(
                "未检测到完整上身",
                "#64748b",
                "请让双耳和双肩完整出现在画面中，避免光线太暗或身体被遮挡。",
            )
            return
        if status.break_sent:
            self._set_status(
                "该休息了",
                ORANGE,
                "已经连续学习较久，起来活动一下，让眼睛放松。休息后可点“重置计时”。",
            )
            return
        a = status.assessment
        if a is not None and a.is_bad:
            self._set_status(
                "注意：" + "、".join(a.reasons),
                ORANGE,
                "保持 2 秒以上会触发提醒；如果刚换了姿势或座位，建议重新校准。",
            )
        else:
            self._set_status("坐姿良好", GREEN, "继续保持，学习一段时间后记得活动一下。")

    def _on_alert(self, alert: AlertEvent, now_mono: float) -> None:
        self._last_alert_text = f"{time.strftime('%H:%M:%S')}  {alert.title}：{alert.message}"
        self.last_alert_label.config(text=self._last_alert_text)
        self.store.add_alert(alert.kind, alert.message)
        self.session_alert_count += 1
        if self.config.sound_enabled:
            play_alert(alert.kind)
        self._refresh_stats(now_mono, force=True)

    def _show_frame(self, frame) -> None:
        h, w = frame.shape[:2]
        scale = min(VIDEO_W / w, VIDEO_H / h)
        nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
        top = (VIDEO_H - nh) // 2
        left = (VIDEO_W - nw) // 2
        canvas = cv2.copyMakeBorder(
            resized, top, VIDEO_H - nh - top, left, VIDEO_W - nw - left,
            cv2.BORDER_CONSTANT, value=(2, 6, 23),
        )
        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        self._photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.video_label.config(image=self._photo, text="")

    # ------------------------------------------------------------------- close
    def on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        try:
            self._finish_session(time.monotonic())
        except Exception:
            pass
        try:
            self.config.save(self.config_path)
        except Exception:
            pass
        try:
            self.cap.release()
        except Exception:
            pass
        try:
            self.tracker.close()
        except Exception:
            pass
        try:
            self.store.close()
        except Exception:
            pass
        try:
            self.hardware.close()
        except Exception:
            pass
        self.root.destroy()
