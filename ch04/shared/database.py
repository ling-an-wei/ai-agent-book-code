"""本機客服案例的合成資料與 SQLite 存取。"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def database_path() -> Path:
    return Path(os.getenv("SUPPORT_DB", ROOT / "support.sqlite3")).expanduser()


def connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def init_db() -> None:
    """建立合成案例資料；重啟不會重複插入。"""
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS knowledge_base (
                id TEXT PRIMARY KEY,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                version TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                features TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL UNIQUE,
                message TEXT NOT NULL,
                emotion TEXT NOT NULL,
                severity TEXT NOT NULL,
                category TEXT NOT NULL,
                classification_source TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        db.executemany(
            "INSERT OR IGNORE INTO knowledge_base VALUES (?, ?, ?, ?)",
            [
                ("K01", "如何重設密碼？", "在本案例的登入畫面選擇「忘記密碼」，依畫面提示提出重設申請。", "2026-12"),
                ("K02", "雲端儲存支援備份嗎？", "案例中的雲端儲存方案提供自動備份；實際服務條件應以正式產品文件為準。", "2026-12"),
                ("K03", "如何查詢帳單？", "在本案例的帳戶頁開啟「帳單」即可查看費用紀錄。", "2026-12"),
            ],
        )
        db.executemany(
            "INSERT OR IGNORE INTO products VALUES (?, ?, ?, ?)",
            [
                ("P01", "團隊儲存", "供團隊共用檔案的合成方案。", "雲端儲存,檔案,團隊,備份"),
                ("P02", "託管資料庫", "供應用程式保存結構化資料的合成方案。", "資料庫,查詢,備份"),
                ("P03", "網站加速", "供網站靜態內容傳遞的合成方案。", "網站,加速,內容傳遞"),
            ],
        )


def knowledge_rows() -> list[dict]:
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM knowledge_base ORDER BY id")]


def product_rows() -> list[dict]:
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM products ORDER BY id")]


def get_feedback(request_id: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM feedback WHERE request_id = ?", (request_id,)).fetchone()
        return dict(row) if row else None


def save_feedback(request_id: str, message: str, labels: dict) -> tuple[int, bool]:
    """以請求識別碼去重；同鍵不同內容視為衝突。"""
    if not request_id or len(request_id) > 128:
        raise ValueError("請求識別碼無效")
    with connect() as db:
        existing = db.execute(
            "SELECT id, message FROM feedback WHERE request_id = ?", (request_id,)
        ).fetchone()
        if existing:
            if existing["message"] != message:
                raise ValueError("同一請求識別碼對應不同內容")
            return existing["id"], False
        now = datetime.now(timezone.utc).isoformat()
        try:
            cursor = db.execute(
                """INSERT INTO feedback
                   (request_id, message, emotion, severity, category,
                    classification_source, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (request_id, message, labels["emotion"], labels["severity"],
                 labels["category"], labels["source"], now),
            )
            return cursor.lastrowid, True
        except sqlite3.IntegrityError:
            # 另一個請求可能已在首次查詢之後寫入同一鍵。
            existing = db.execute(
                "SELECT id, message FROM feedback WHERE request_id = ?", (request_id,)
            ).fetchone()
            if existing and existing["message"] == message:
                return existing["id"], False
            raise ValueError("同一請求識別碼對應不同內容")


def feedback_stats(days: int) -> dict:
    if not 1 <= days <= 90:
        raise ValueError("統計期間須介於 1 至 90 天")
    now = datetime.now(timezone.utc)
    current_start = (now - timedelta(days=days)).isoformat()
    previous_start = (now - timedelta(days=days * 2)).isoformat()
    end = now.isoformat()
    with connect() as db:
        current = db.execute(
            "SELECT COUNT(*) FROM feedback WHERE created_at >= ? AND created_at < ?",
            (current_start, end),
        ).fetchone()[0]
        previous = db.execute(
            "SELECT COUNT(*) FROM feedback WHERE created_at >= ? AND created_at < ?",
            (previous_start, current_start),
        ).fetchone()[0]
        categories = {
            row["category"]: row["n"] for row in db.execute(
                """SELECT category, COUNT(*) AS n FROM feedback
                   WHERE created_at >= ? AND created_at < ?
                   GROUP BY category ORDER BY n DESC, category""",
                (current_start, end),
            )
        }
        severities = {
            row["severity"]: row["n"] for row in db.execute(
                """SELECT severity, COUNT(*) AS n FROM feedback
                   WHERE created_at >= ? AND created_at < ?
                   GROUP BY severity ORDER BY n DESC, severity""",
                (current_start, end),
            )
        }
    return {
        "days": days,
        "current_count": current,
        "previous_count": previous,
        "categories": categories,
        "severities": severities,
        "trend_available": current + previous >= 20,
    }
