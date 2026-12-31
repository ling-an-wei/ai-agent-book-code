import argparse
import asyncio
import json
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

import httpx
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


async def connect_to_server(server_path: Path, stack: AsyncExitStack) -> ClientSession:
    params = StdioServerParameters(command=sys.executable, args=[str(server_path)])
    read, write = await stack.enter_async_context(stdio_client(params))
    session = await stack.enter_async_context(ClientSession(read, write))
    await session.initialize()
    return session


async def call_llm_with_tools(messages: list[dict], tools: list[dict]) -> dict:
    base_url = os.getenv("BASE_URL", "").rstrip("/")
    api_key = os.getenv("API_KEY", "")
    model = os.getenv("MODEL_NAME", "")
    if not all((base_url, api_key, model)):
        raise ValueError("請在 .env 設定 BASE_URL、API_KEY 與 MODEL_NAME。")
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": model, "messages": messages, "tools": tools,
                  "tool_choice": "auto", "max_tokens": 2048},
        )
        response.raise_for_status()
        return response.json()


async def main(offline: bool) -> None:
    async with AsyncExitStack() as stack:
        session = await connect_to_server(ROOT / "chartgen/server.py", stack)
        listed = await session.list_tools()
        tools = [{"type": "function", "function": {
            "name": tool.name, "description": tool.description or "",
            "parameters": tool.inputSchema,
        }} for tool in listed.tools]
        allowed = {tool.name for tool in listed.tools}
        print("已連線，工具：" + "、".join(sorted(allowed)))
        if offline:
            result = await session.call_tool("draw_chart", {"data": [100, 120, 130, 90, 80]})
            if result.isError:
                raise RuntimeError("圖表工具執行失敗。")
            print("本機工具呼叫成功")
            for item in result.content:
                if item.type == "text":
                    print("圖片：" + Path(item.text).name)
            return

        messages = [{"role": "user", "content": "請將銷售量 100、120、130、90、80 繪成折線圖。"}]
        for _ in range(5):
            response = await call_llm_with_tools(messages, tools)
            choice = response["choices"][0]
            if choice.get("finish_reason") == "length":
                raise RuntimeError("模型回覆達到輸出上限。")
            message = choice["message"]
            calls = message.get("tool_calls") or []
            if not calls:
                print(message.get("content") or "模型未提供文字回覆。")
                return
            assistant = {"role": "assistant", "content": message.get("content"),
                         "tool_calls": calls}
            if message.get("reasoning_content") is not None:
                assistant["reasoning_content"] = message["reasoning_content"]
            messages.append(assistant)
            for call in calls:
                name = call["function"]["name"]
                if name not in allowed:
                    raise ValueError("模型要求呼叫未允許的工具。")
                args = json.loads(call["function"]["arguments"])
                if not isinstance(args, dict):
                    raise ValueError("工具參數必須為 JSON 物件。")
                result = await session.call_tool(name, args)
                if result.isError:
                    content = "工具執行失敗，請檢查輸入。"
                else:
                    content = "\n".join(
                        "圖片檔名：" + Path(item.text).name
                        for item in result.content if item.type == "text"
                    )
                messages.append({"role": "tool", "tool_call_id": call["id"],
                                 "content": content})
        raise RuntimeError("已達工具呼叫次數上限。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="直接呼叫本機工具，不使用模型")
    asyncio.run(main(parser.parse_args().offline))
