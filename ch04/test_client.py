"""第 4 章的 A2A 客戶端：卡片、單次查詢與端到端驗收。"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from uuid import uuid4

import httpx
from a2a.client import A2ACardResolver

from agents.coordinator.main import ENDPOINTS
from shared.protocol import send_a2a
from shared.services import classify_feedback

COORDINATOR = "http://127.0.0.1:8000"


async def cards() -> None:
    endpoints = {"coordinator": COORDINATOR, **ENDPOINTS}
    async with httpx.AsyncClient(timeout=5) as http:
        for key, url in endpoints.items():
            card = await A2ACardResolver(httpx_client=http, base_url=url).get_agent_card()
            interface = card.supported_interfaces[0]
            print(f"{card.name}：{interface.protocol_binding} {interface.protocol_version}，端口 {url.rsplit(':', 1)[1]}")


async def ask(query: str, request_id: str | None = None) -> dict:
    response = await send_a2a(COORDINATOR, query, request_id)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    if not response["ok"]:
        raise RuntimeError(response.get("error", "協調器回傳錯誤"))
    return response["result"]


async def smoke() -> None:
    cases = [
        ("如何重設密碼？", "knowledge"),
        ("推薦雲端儲存方案", "recommendation"),
        ("我要反映重複扣款，請協助查明。", "feedback"),
        ("分析近7天的回饋", "analysis"),
    ]
    request_id = "check-" + uuid4().hex
    feedback_id = None
    for index, (query, expected) in enumerate(cases, 1):
        response = await send_a2a(COORDINATOR, query, request_id if expected == "feedback" else None)
        if not response["ok"] or response["result"]["route"] != expected or response["result"]["status"] != "completed":
            raise AssertionError(f"情境 {index} 未通過：{response}")
        data = response["result"]["data"]
        if expected == "knowledge" and data.get("source_ids") != ["K01"]:
            raise AssertionError("知識回答沒有正確來源")
        if expected == "feedback":
            feedback_id = data["feedback_id"]
            if not data["review_required"] or data["severity"] != "緊急":
                raise AssertionError("重複扣款未進入人工覆核")
        print(f"情境 {index}：{expected}，完成" + (f"，來源 K01" if expected == "knowledge" else ""))
    repeated = await send_a2a(COORDINATOR, cases[2][0], request_id)
    if not repeated["ok"] or repeated["result"]["status"] != "completed":
        raise AssertionError("回饋重試未完成")
    data = repeated["result"]["data"]
    if data["feedback_id"] != feedback_id or data["created"]:
        raise AssertionError("回饋重試產生了重複紀錄")
    print(f"同一請求重試：回饋 {feedback_id} 未重複新增")
    no_answer = await send_a2a(COORDINATOR, "如何申請海外發票？")
    if not no_answer["ok"] or no_answer["result"]["status"] != "completed":
        raise AssertionError("無答案問題未取得明確結果")
    if no_answer["result"]["data"].get("found"):
        raise AssertionError("無答案問題被誤判為有答案")
    print("無答案問題：已拒絕臆測")
    print("端到端驗收：6 項檢查通過")


async def model_check() -> None:
    labels = await classify_feedback("示例帳單重複扣款，我很失望。")
    print(json.dumps(labels, ensure_ascii=False, indent=2))
    if labels["source"] != "模型":
        raise RuntimeError("模型輸出未通過驗證，已使用明確標記的規則結果")
    print("真實模型分類：已完成；緊急程度仍由程式規則決定")


def main() -> None:
    parser = argparse.ArgumentParser(description="第 4 章 A2A 客服案例驗證")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("cards")
    ask_parser = sub.add_parser("ask")
    ask_parser.add_argument("query")
    ask_parser.add_argument("--request-id")
    sub.add_parser("smoke")
    sub.add_parser("model-check")
    args = parser.parse_args()
    try:
        if args.command == "cards":
            asyncio.run(cards())
        elif args.command == "ask":
            asyncio.run(ask(args.query, args.request_id))
        elif args.command == "smoke":
            asyncio.run(smoke())
        else:
            asyncio.run(model_check())
    except (httpx.HTTPError, AssertionError, RuntimeError, ValueError) as exc:
        print(f"驗證失敗：{exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
