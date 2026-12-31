"""把已核對的回饋候選交給模型，產生帶證據 ID 的核查假說。"""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

from research import _connect, review_candidates


def model_config(path: Path) -> tuple[str, str, str]:
    values = dict(os.environ)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            values.setdefault(name.strip(), value.strip().strip('"').strip("'"))
    base, key, model = (values.get(name, "") for name in ("BASE_URL", "API_KEY", "MODEL_NAME"))
    if not all((base, key, model)):
        raise ValueError("請在 .env 設定 BASE_URL、API_KEY、MODEL_NAME")
    return base, key, model


def validate_hypotheses(data: object, allowed_ids: set[str]) -> list[dict]:
    if not isinstance(data, dict) or not isinstance(data.get("hypotheses"), list):
        raise ValueError("模型未返回 hypotheses 清單")
    items = data["hypotheses"]
    if not 1 <= len(items) <= 3:
        raise ValueError("模型假說數量須介於 1 至 3")
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("模型假說格式不正確")
        for name in ("question", "verification_step"):
            value = item.get(name)
            if not isinstance(value, str) or not value.strip() or len(value) > 240:
                raise ValueError(f"模型假說缺少有效的 {name}")
        ids = item.get("evidence_ids")
        if not isinstance(ids, list) or not ids or len(ids) > 6 or any(
            not isinstance(value, str) or value not in allowed_ids for value in ids
        ):
            raise ValueError("模型引用了本輪候選以外的回饋 ID")
    return items


def model_brief(db: Path, start: str, end: str, minimum: int, env_path: Path) -> dict:
    candidates = review_candidates(db, start, end, minimum)
    if not candidates:
        return {"candidates": [], "hypotheses": []}
    ids = sorted({item for row in candidates for item in row["evidence_ids"]})
    with _connect(db) as conn:
        placeholders = ",".join("?" for _ in ids)
        rows = conn.execute(
            f"SELECT feedback_id, note FROM feedback WHERE feedback_id IN ({placeholders}) ORDER BY feedback_id",
            ids,
        ).fetchall()
    evidence = [dict(row) for row in rows]
    if {row["feedback_id"] for row in evidence} != set(ids):
        raise ValueError("候選證據 ID 無法回查")
    base, key, model = model_config(env_path)
    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": (
                "你是產品研究助理。僅根據提供的合成回饋，提出 1 至 3 項待核查假說。"
                "只回傳 JSON 物件，格式為 {\"hypotheses\":[{\"question\":\"...\","
                "\"evidence_ids\":[\"F01\"],\"verification_step\":\"...\"}]}。"
                "每項須引用輸入中的證據 ID；不要把假說寫成已證實原因，不要預測留存或市場份額。"
            )},
            {"role": "user", "content": json.dumps({
                "period": [start, end], "candidates": candidates, "evidence": evidence,
            }, ensure_ascii=False)},
        ],
    }
    try:
        response = httpx.post(
            base.rstrip("/") + "/chat/completions", json=payload,
            headers={"Authorization": f"Bearer {key}"}, timeout=35,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        hypotheses = validate_hypotheses(json.loads(content), set(ids))
    except (httpx.HTTPError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("模型請求或 JSON 解析失敗；未產生研究簡報") from exc
    return {"candidates": candidates, "hypotheses": hypotheses}
