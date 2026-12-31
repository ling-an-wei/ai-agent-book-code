"""讓模型選擇本章 MCP 工具，再核對它用工具結果寫出的回答。"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import sys

import httpx
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from analysis import ROOT


CASES = {
    "sales": ("2025 年 1 至 3 月產品 A 的銷售額是多少？請註明合成資料、單位與來源列。", "sales_overview"),
    "finance": ("2025 年第三季的資產負債率是多少？請註明合成資料、計算口徑與來源列。", "finance_overview"),
}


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
        raise ValueError("請在 .env 設定 BASE_URL、API_KEY 與 MODEL_NAME")
    return base, key, model


async def complete(http: httpx.AsyncClient, url: str, key: str, payload: dict) -> dict:
    response = await http.post(url, json=payload, headers={"Authorization": f"Bearer {key}"})
    response.raise_for_status()
    return response.json()["choices"][0]["message"]


def verify_answer(case: str, answer: str, tool_data: dict) -> str:
    if "合成" not in answer:
        raise ValueError("模型回答缺少合成資料標記")
    if case == "sales":
        row = next((item for item in tool_data["by_product"] if item["name"] == "產品 A"), None)
        if row is None:
            raise ValueError("工具結果缺少產品 A")
        value = row["amount"]
        sources = row["source_rows"]
        normalized = answer.replace(",", "").replace("，", "")
        amount = value.split(".")[0]
        start, end = tool_data["period"]
        month_range = re.search(r"2025\s*年\s*1\s*(?:至|到|–|-)\s*3\s*月", answer)
        has_period = (start in answer and end in answer) or month_range is not None
        if (not re.search(rf"(?<!\d){re.escape(amount)}(?:\.00)?(?!\d)", normalized)
                or "元" not in answer or not has_period
                or any(not re.search(rf"(?<!\d){row}(?!\d)", answer) for row in sources)):
            raise ValueError(f"模型回答未通過銷售額、單位與期間核對；回覆：{answer}")
        return f"產品 A：{value} 元；來源列 {sources}"
    value = tool_data["latest_debt_ratio_pct"]
    if value is None:
        raise ValueError("工具結果的資產負債率不適用")
    source_row = tool_data["latest_source_row"]
    if (value not in answer or "2025" not in answer or "萬元" not in answer
            or not re.search(r"第三季|Q3", answer)
            or not re.search(rf"(?<!\d){source_row}(?!\d)", answer)):
        raise ValueError("模型回答未通過比率與季度核對")
    return f"2025Q3 資產負債率：{value}%；來源列 {source_row}"


async def ask(case: str, env_path: Path) -> None:
    base, key, model = model_config(env_path)
    question, expected = CASES[case]
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")], env=dict(os.environ))
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            listed = await session.list_tools()
            tools = [{"type": "function", "function": {
                "name": tool.name, "description": tool.description or "", "parameters": tool.inputSchema,
            }} for tool in listed.tools if tool.name in {"sales_overview", "finance_overview"}]
            messages = [
                {"role": "system", "content": (
                    "你是合成工作簿分析助理。回答前必須先選擇合適工具。"
                    "只能根據工具回傳的數值回答，標明合成資料、期間、單位與來源列。"
                    "用兩到三句繁體中文作答，只回答提問的指標；不要加入其他指標，"
                    "不要推斷資料表沒有提供的明細、真實企業表現或未提供的原因。"
                )},
                {"role": "user", "content": question},
            ]
            url = base.rstrip("/") + "/chat/completions"
            async with httpx.AsyncClient(timeout=40) as http:
                first = await complete(http, url, key, {
                    "model": model, "messages": messages, "tools": tools,
                    "tool_choice": "auto", "temperature": 0,
                })
                calls = first.get("tool_calls") or []
                chosen = [item.get("function", {}).get("name") for item in calls]
                allowed = {item["function"]["name"] for item in tools}
                if not 1 <= len(calls) <= 6 or expected not in chosen or any(name not in allowed for name in chosen):
                    raise ValueError(f"模型未選擇所需工具 {expected}，或呼叫超出範圍；實際工具：{chosen}")
                messages.append({"role": "assistant", "content": first.get("content"), "tool_calls": calls})
                tool_data = None
                for call in calls:
                    name = call["function"]["name"]
                    arguments = json.loads(call["function"]["arguments"] or "{}")
                    if not isinstance(arguments, dict):
                        raise ValueError("模型工具參數不是 JSON 物件")
                    result = await session.call_tool(name, arguments)
                    if result.isError:
                        raise ValueError(f"MCP 工具 {name} 呼叫失敗")
                    content = "".join(getattr(item, "text", "") for item in result.content)
                    if name == expected:
                        tool_data = json.loads(content)
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": content})
                second = await complete(http, url, key, {
                    "model": model, "messages": messages, "temperature": 0,
                })
                answer = re.sub(r"\s+", " ", (second.get("content") or "").replace("**", "")).strip()
    if tool_data is None:
        raise ValueError("缺少所需的工具結果")
    fact = verify_answer(case, answer, tool_data)
    print(f"問題：{question}")
    print(f"模型選擇工具：{', '.join(chosen)}")
    print(f"程式核對：{fact}")
    print(f"模型回答：{answer}")
    print("數值與期間檢查：通過；原因解釋仍須人工核對")


def main() -> None:
    parser = argparse.ArgumentParser(description="模型選工具、MCP 執行、回答核對")
    parser.add_argument("case", choices=CASES)
    parser.add_argument("--env", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    try:
        asyncio.run(ask(args.case, args.env))
    except ExceptionGroup as group:
        cause: Exception = group
        while isinstance(cause, ExceptionGroup):
            cause = cause.exceptions[0]
        parser.exit(2, f"問答未通過：{cause}\n")
    except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError, httpx.HTTPError) as exc:
        parser.exit(2, f"問答未通過：{exc}\n")


if __name__ == "__main__":
    main()
