"""以合成回饋建立可追溯的產品研究資料；不推測個人行為。"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Iterator


ROOT = Path(__file__).resolve().parent
CHANNELS = {"客服", "問卷", "訪談"}
TOPICS = {"搜尋", "匯出", "通知", "價格"}
SENTIMENTS = {"正面", "中性", "負面"}


def _date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("日期須使用有效的 YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise ValueError("日期須使用有效的 YYYY-MM-DD")
    return parsed


def _period(start: str, end: str) -> tuple[str, str]:
    first, last = _date(start), _date(end)
    if first > last:
        raise ValueError("期間起日不可晚於迄日")
    if (last - first).days > 365:
        raise ValueError("單次查詢期間最多 366 天")
    return first.isoformat(), last.isoformat()


@contextmanager
def _connect(db: Path) -> Iterator[sqlite3.Connection]:
    if not db.is_file():
        raise ValueError("資料庫尚未初始化；請先執行 seed")
    conn = sqlite3.connect(db, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db: Path) -> None:
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db, timeout=5)
    try:
        with conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS feedback (
                feedback_id TEXT PRIMARY KEY,
                respondent_id TEXT NOT NULL,
                channel TEXT NOT NULL,
                submitted_on TEXT NOT NULL,
                topic TEXT NOT NULL,
                sentiment TEXT NOT NULL,
                note TEXT NOT NULL
            )""")
            conn.execute("CREATE INDEX IF NOT EXISTS feedback_date ON feedback(submitted_on)")
    finally:
        conn.close()


def record_feedback(db: Path, item: dict) -> dict:
    required = {"feedback_id", "respondent_id", "channel", "submitted_on", "topic", "sentiment", "note"}
    if not isinstance(item, dict) or set(item) != required:
        raise ValueError("回饋欄位須與資料契約一致")
    for name in ("feedback_id", "respondent_id", "note"):
        value = item[name]
        if not isinstance(value, str) or not value.strip() or len(value) > (300 if name == "note" else 40):
            raise ValueError(f"{name} 須為非空字串且符合長度限制")
    if any(not isinstance(item[name], str) for name in ("channel", "topic", "sentiment")):
        raise ValueError("來源、主題或情緒標籤須為文字")
    if item["channel"] not in CHANNELS or item["topic"] not in TOPICS or item["sentiment"] not in SENTIMENTS:
        raise ValueError("來源、主題或情緒標籤不在允許清單")
    _date(item["submitted_on"])
    with _connect(db) as conn:
        existing = conn.execute(
            "SELECT * FROM feedback WHERE feedback_id=?",
            (item["feedback_id"],),
        ).fetchone()
        if existing:
            if dict(existing) != item:
                raise ValueError("回饋識別碼已存在，內容不一致")
            return {
                "feedback_id": item["feedback_id"],
                "status": "已存在，未重複寫入",
            }
        conn.execute("""INSERT INTO feedback
            (feedback_id, respondent_id, channel, submitted_on, topic, sentiment, note)
            VALUES (:feedback_id, :respondent_id, :channel, :submitted_on, :topic, :sentiment, :note)""", item)
    return {"feedback_id": item["feedback_id"], "status": "已記錄"}


def seed(db: Path) -> int:
    init_db(db)
    rows = json.loads((ROOT / "data" / "sample_feedback.json").read_text(encoding="utf-8"))
    inserted = 0
    for item in rows:
        inserted += record_feedback(db, item)["status"] == "已記錄"
    return inserted


def feedback_summary(db: Path, start: str, end: str) -> dict:
    start, end = _period(start, end)
    with _connect(db) as conn:
        rows = conn.execute("""SELECT respondent_id, channel, topic, sentiment
            FROM feedback WHERE submitted_on BETWEEN ? AND ?""", (start, end)).fetchall()
    return {
        "period": [start, end], "feedback_count": len(rows),
        "respondent_count": len({row["respondent_id"] for row in rows}),
        "by_channel": dict(sorted(Counter(row["channel"] for row in rows).items())),
        "by_topic": dict(sorted(Counter(row["topic"] for row in rows).items())),
        "by_sentiment": dict(sorted(Counter(row["sentiment"] for row in rows).items())),
    }


def compare_periods(
    db: Path, first_start: str, first_end: str,
    second_start: str, second_end: str,
) -> dict:
    a, b = _period(first_start, first_end), _period(second_start, second_end)
    first_days = (_date(a[1]) - _date(a[0])).days
    second_days = (_date(b[1]) - _date(b[0])).days
    if first_days != second_days:
        raise ValueError("比較期間須等長")
    if _date(a[1]) >= _date(b[0]):
        raise ValueError("比較期間須依時間排列且不可重疊")
    first, second = feedback_summary(db, *a), feedback_summary(db, *b)
    return {"first": first, "second": second,
            "count_difference": second["feedback_count"] - first["feedback_count"],
            "caution": "僅比較已記錄筆數；樣本來源與母體未知，不代表市場趨勢或滿意度變化。"}


def topic_groups(db: Path, start: str, end: str) -> list[dict]:
    start, end = _period(start, end)
    with _connect(db) as conn:
        rows = conn.execute("""SELECT feedback_id, respondent_id, topic, sentiment
            FROM feedback WHERE submitted_on BETWEEN ? AND ? ORDER BY topic, feedback_id""",
            (start, end)).fetchall()
    groups = []
    for topic in sorted(TOPICS):
        subset = [row for row in rows if row["topic"] == topic]
        if subset:
            respondents = {row["respondent_id"] for row in subset}
            negative = sum(
                row["sentiment"] == "負面" for row in subset
            )
            ids = [row["feedback_id"] for row in subset]
            groups.append({
                "topic": topic,
                "feedback_count": len(subset),
                "respondent_count": len(respondents),
                "negative_count": negative,
                "feedback_ids": ids,
            })
    return groups


def respondent_summary(db: Path, respondent_id: str) -> dict:
    if not isinstance(respondent_id, str) or not respondent_id.strip() or len(respondent_id) > 40:
        raise ValueError("受訪者識別碼無效")
    with _connect(db) as conn:
        rows = conn.execute("""SELECT feedback_id, submitted_on, topic, sentiment FROM feedback
            WHERE respondent_id=? ORDER BY submitted_on, feedback_id""", (respondent_id,)).fetchall()
    return {"respondent_id": respondent_id, "feedback_count": len(rows),
            "observations": [dict(row) for row in rows],
            "caution": "只列已記錄回饋，不構成經驗證的使用者輪廓。"}


def compare_products(product_ids: list[str]) -> dict:
    if (not isinstance(product_ids, list) or not 2 <= len(product_ids) <= 3
            or any(not isinstance(product_id, str) for product_id in product_ids)
            or len(set(product_ids)) != len(product_ids)):
        raise ValueError("請指定 2 至 3 個不重複的產品 ID")
    catalog = json.loads((ROOT / "data" / "sample_catalog.json").read_text(encoding="utf-8"))
    known = {item["product_id"]: item for item in catalog["products"]}
    if any(product_id not in known for product_id in product_ids):
        raise ValueError("產品 ID 不在合成型錄中")
    return {"source": catalog["source"], "as_of": catalog["as_of"],
            "products": [known[product_id] for product_id in product_ids],
            "caution": "功能欄位是合成資料；沒有價格、使用者數或市場份額，不能作市場排名。"}


def review_candidates(db: Path, start: str, end: str, minimum: int = 2) -> list[dict]:
    start, end = _period(start, end)
    if not isinstance(minimum, int) or isinstance(minimum, bool) or not 1 <= minimum <= 20:
        raise ValueError("最低筆數須為 1 至 20 的整數")
    with _connect(db) as conn:
        rows = conn.execute("""SELECT topic, feedback_id, respondent_id FROM feedback
            WHERE submitted_on BETWEEN ? AND ? AND sentiment='負面'
            ORDER BY topic, feedback_id""", (start, end)).fetchall()
    candidates = []
    for topic in sorted(TOPICS):
        subset = [row for row in rows if row["topic"] == topic]
        if len(subset) >= minimum:
            candidates.append({"topic": topic, "negative_feedback_count": len(subset),
                               "respondent_count": len({row["respondent_id"] for row in subset}),
                               "evidence_ids": [row["feedback_id"] for row in subset],
                               "next_step": "由產品負責人核對原始回饋、影響範圍及修復成本"})
    return candidates
