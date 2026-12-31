"""實際建立 stdio ClientSession，逐一核對五項工具。"""

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


ROOT = Path(__file__).resolve().parent


async def verify() -> None:
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")], env=dict(os.environ))
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            expected = {"code_overview", "module_dependencies", "function_call_sites",
                        "maintenance_signals", "structure_document"}
            assert names == expected, f"工具清單不符：{names}"
            print(f"MCP stdio 連線成功；列出 {len(names)} 項唯讀工具")
            snapshot_hash = None
            for name in sorted(expected):
                response = await session.call_tool(name, {})
                assert not response.isError, f"{name}：{response.content}"
                payload = json.loads("".join(getattr(item, "text", "") for item in response.content))
                assert payload["狀態"] == "完整" and len(payload["快照_SHA256"]) == 64
                if snapshot_hash is None:
                    snapshot_hash = payload["快照_SHA256"]
                assert payload["快照_SHA256"] == snapshot_hash, "工具回覆的來源快照不一致"
                if name == "code_overview":
                    assert payload["狀態"] == "完整" and payload["掃描"]["成功解析檔案數"] == 6
                elif name == "module_dependencies":
                    assert {("store.orders", "store.users"), ("store.orders", "store.catalog")} <= {
                        (edge["來源"], edge["目標"]) for edge in payload["結果"]["依賴邊"]}
                elif name == "function_call_sites":
                    assert len(payload["結果"]["可對應呼叫位置"]) == 1 and len(payload["結果"]["同名但未能對應"]) == 1
                elif name == "maintenance_signals":
                    assert "門檻" in payload["結果"] and "提示" in payload["結果"]
                else:
                    assert "快照 SHA-256" in payload["文件"]
                print(f"{name}：協定呼叫與預期欄位核對通過")


if __name__ == "__main__":
    asyncio.run(verify())
