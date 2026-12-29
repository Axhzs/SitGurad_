"""Local SQLite statistics storage (only metrics/alerts, never images)."""
from __future__ import annotations

import csv
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).isoformat(timespec="seconds")


class StatsStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                start_ts TEXT NOT NULL,
                end_ts TEXT,
                seconds REAL NOT NULL DEFAULT 0,
                alerts INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                kind TEXT NOT NULL,
                message TEXT NOT NULL
            )
            """
        )
        self.conn.commit()

    def start_session(self, ts: Optional[float] = None) -> int:
        cur = self.conn.execute(
            "INSERT INTO sessions(start_ts, end_ts, seconds, alerts) VALUES(?, NULL, 0, 0)",
            (_iso(ts if ts is not None else time.time()),),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def update_session(self, session_id: int, seconds: float, alerts: int) -> None:
        self.conn.execute(
            "UPDATE sessions SET seconds=?, alerts=? WHERE id=?",
            (float(seconds), int(alerts), int(session_id)),
        )
        self.conn.commit()

    def finish_session(
        self, session_id: int, ts: Optional[float], seconds: float, alerts: int
    ) -> None:
        self.conn.execute(
            "UPDATE sessions SET end_ts=?, seconds=?, alerts=? WHERE id=?",
            (_iso(ts if ts is not None else time.time()), float(seconds), int(alerts), int(session_id)),
        )
        self.conn.commit()

    def add_alert(self, kind: str, message: str, ts: Optional[float] = None) -> None:
        self.conn.execute(
            "INSERT INTO alerts(ts, kind, message) VALUES(?, ?, ?)",
            (_iso(ts if ts is not None else time.time()), kind, message),
        )
        self.conn.commit()

    def today_summary(self, now: Optional[float] = None) -> Dict:
        day = datetime.fromtimestamp(now if now is not None else time.time()).date().isoformat()
        row = self.conn.execute(
            "SELECT COALESCE(SUM(seconds), 0), COALESCE(SUM(alerts), 0), COUNT(*) "
            "FROM sessions WHERE start_ts LIKE ?",
            (day + "%",),
        ).fetchone()
        by_kind = dict(
            self.conn.execute(
                "SELECT kind, COUNT(*) FROM alerts WHERE ts LIKE ? GROUP BY kind",
                (day + "%",),
            ).fetchall()
        )
        return {
            "date": day,
            "seconds": float(row[0] or 0.0),
            "alerts": int(row[1] or 0) + 0,
            "sessions": int(row[2] or 0),
            "by_kind": by_kind,
        }

    def export_alerts_csv(self, path: Path | str) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.conn.execute(
            "SELECT ts, kind, message FROM alerts ORDER BY id"
        ).fetchall()
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["时间", "类型", "提醒内容"])
            writer.writerows(rows)
        return path

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass
