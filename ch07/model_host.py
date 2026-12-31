"""模型選擇唯讀 MCP 工具，Host 執行並核對決策狀態。"""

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


ROOT = Path(__file__).resolve().parent
CASES = {
    "proposal": ("2026 年市場推廣申請的建議額是多少？這筆建議是否已核准？", "budget_proposal"),
    "execution": ("截至 2025 年 10 月 31 日，整體預算執行率是多少？", "budget_execution"),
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


def verify_answer(case: str, answer: str, data: dict) -> str:
    if "合成" not in answer:
        raise ValueError("回答缺少合成資料標記")
    if case == "proposal":
        row = next(item for item in data["明細"] if item["申請編號"] == "R02")
        number = str(row["建議額_元"])
        normalized = answer.replace(",", "").replace("，", "")
        if (number not in normalized or "元" not in answer or "建議" not in answer
                or not any(word in answer for word in ("未核准", "尚未核准", "待人工審核", "非核准"))):
            raise ValueError("市場推廣回答的金額或審批狀態不符")
        return f"R02 建議 {number} 元；非核准額"
    if data["整體執行率_百分比"] is not None:
        raise ValueError("樣本的整體執行率應不適用")
    coverage = str(data["實際額已知覆蓋_百分比"])
    if (not any(word in answer for word in ("不適用", "無法計算", "不能計算"))
            or not any(word in answer for word in ("缺漏", "空白", "未提供"))
            or coverage not in answer or "覆蓋" not in answer):
        raise ValueError("模型混淆了缺值、資料覆蓋率與整體執行率")
    return f"整體執行率不適用；已知資料覆蓋 {coverage}%"


async def complete(http: httpx.AsyncClient, url: str, key: str, payload: dict) -> dict:
    response = await http.post(url, json=payload, headers={"Authorization": f"Bearer {key}"})
    response.raise_for_status()
    return response.json()["choices"][0]["message"]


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
            }} for tool in listed.tools]
            messages = [
                {"role": "system", "content": (
                    "你是合成資料決策草案助理。必須先選擇一項最合適的工具，僅依工具結果回答。"
                    "使用繁體中文，標明合成資料；區分建議額與核准額、覆蓋率與執行率。"
                    "如實際額缺漏，明確說整體執行率不適用，並可補充已知資料覆蓋率。"
                    "不要推斷未提供的核准結果、支出原因或企業績效。回答簡短。"
                )},
                {"role": "user", "content": question},
            ]
            url = base.rstrip("/") + "/chat/completions"
            async with httpx.AsyncClient(timeout=50) as http:
                first = await complete(http, url, key, {
                    "model": model, "messages": messages, "tools": tools,
                    "tool_choice": "auto", "temperature": 0,
                })
                calls = first.get("tool_calls") or []
                chosen = [item.get("function", {}).get("name") for item in calls]
                allowed = {item["function"]["name"] for item in tools}
                if not 1 <= len(calls) <= 4 or chosen != [expected] or any(name not in allowed for name in chosen):
                    raise ValueError(f"模型選用工具不符；預期 {expected}，實際 {chosen}")
                messages.append({"role": "assistant", "content": first.get("content"), "tool_calls": calls})
                call = calls[0]
                arguments = json.loads(call["function"]["arguments"] or "{}")
                if arguments != {}:
                    raise ValueError("本章工具不接受參數")
                result = await session.call_tool(expected, {})
                if result.isError:
                    raise ValueError(f"MCP 工具呼叫失敗：{expected}")
                payload = "".join(getattr(item, "text", "") for item in result.content)
                data = json.loads(payload)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": payload})
                second = await complete(http, url, key, {"model": model, "messages": messages, "temperature": 0})
                answer = re.sub(r"\s+", " ", (second.get("content") or "").replace("**", "")).strip()
    fact = verify_answer(case, answer, data)
    print(f"問題：{question}")
    print(f"模型選擇工具：{expected}")
    print(f"程式核對：{fact}")
    print(f"模型回答：{answer}")
    print("金額與狀態檢查：通過；業務判斷仍須人工審核")


def main() -> None:
    parser = argparse.ArgumentParser(description="模型選工具、MCP 執行、狀態核對")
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
    except (ValueError, KeyError, IndexError, TypeError, StopIteration, json.JSONDecodeError, httpx.HTTPError) as exc:
        parser.exit(2, f"問答未通過：{exc}\n")


if __name__ == "__main__":
    main()
