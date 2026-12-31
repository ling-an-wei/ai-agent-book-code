"""模型選擇程式碼分析 MCP 工具，Host 核對來源與候選語氣。"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

import httpx
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


ROOT = Path(__file__).resolve().parent
CASES = {
    "impact": ("修改 store.users 時，哪些模組可能需要檢查？這能證明它們一定會壞嗎？", "module_dependencies"),
    "calls": ("store.users:get_user 有幾處可對應呼叫？同名的 repository.get_user 也能確認嗎？", "function_call_sites"),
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
    parsed = json.loads(answer)
    if not isinstance(parsed, dict):
        raise ValueError("模型回答必須是 JSON 物件")
    if data["狀態"] != "完整" or data["失敗"]:
        raise ValueError("樣本掃描不完整，不可套用完整結論")
    if case == "impact":
        modules = data["結果"]["潛在受影響模組"]["store.users"]
        if (set(parsed) != {"modules", "basis", "proves_failure"}
                or not isinstance(parsed["modules"], list)
                or parsed["modules"] != modules
                or parsed["basis"] != "static_import"
                or parsed["proves_failure"] is not False):
            raise ValueError("模型增減了潛在模組，或把靜態導入當成確定故障")
        return f"靜態導入的潛在檢查模組：{', '.join(modules)}"
    calls = data["結果"]
    if len(calls["可對應呼叫位置"]) != 1 or len(calls["同名但未能對應"]) != 1:
        raise ValueError("樣本呼叫位置數量已變")
    if (set(parsed) != {"confirmed_count", "ambiguous_count", "confirmed_name", "ambiguous_name", "ambiguity_resolved"}
            or type(parsed["confirmed_count"]) is not int or parsed["confirmed_count"] != 1
            or type(parsed["ambiguous_count"]) is not int or parsed["ambiguous_count"] != 1
            or parsed["confirmed_name"] != "lookup_user"
            or parsed["ambiguous_name"] != "repository.get_user"
            or parsed["ambiguity_resolved"] is not False):
        raise ValueError("回答混淆可對應呼叫與同名歧義")
    return "可對應呼叫一處；repository.get_user 保留歧義"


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
                    "你是合成 Python 專案的維護助理。必須先選擇一項最合適的工具，僅依工具結果回答。"
                    "工具回覆後只輸出 JSON 物件，不加解釋或 Markdown。"
                    "impact 題只從結果.潛在受影響模組.store.users 原樣取完整陣列，不增減模組；"
                    "輸出 {modules: 字串陣列, basis: 'static_import', proves_failure: false}。"
                    "calls 題輸出 {confirmed_count: 整數, ambiguous_count: 整數,"
                    "confirmed_name: 'lookup_user', ambiguous_name: 'repository.get_user', ambiguity_resolved: false}。"
                    "若結果是部分結果，也不得補造沒有讀到的檔案。"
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
                second = await complete(http, url, key, {
                    "model": model, "messages": messages, "temperature": 0,
                    "response_format": {"type": "json_object"},
                })
                answer = (second.get("content") or "").strip()
    fact = verify_answer(case, answer, data)
    print(f"問題：{question}")
    print(f"模型選擇工具：{expected}")
    print(f"程式核對：{fact}")
    print("模型結構化回答：")
    for name, value in json.loads(answer).items():
        print(f"  {name}: {value}")
    print("來源與限定語檢查：通過；實際變更仍須維護者審核")


def main() -> None:
    parser = argparse.ArgumentParser(description="模型選工具、MCP 執行、來源核對")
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
