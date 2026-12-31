"""真正啟動 stdio Server，逐一呼叫四項工具並核對結果。"""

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
            listed = await session.list_tools()
            names = {tool.name for tool in listed.tools}
            expected = {"budget_proposal", "budget_execution", "sales_forecast", "production_draft"}
            if names != expected:
                raise AssertionError(f"工具清單不符：{names}")
            print(f"MCP 連線成功；工具清單：{len(names)} 項")
            for name, field in [
                ("budget_proposal", ("建議總額_元", 650000)),
                ("budget_execution", ("整體執行率_百分比", None)),
                ("sales_forecast", ("樣本月數", 24)),
                ("production_draft", ("狀態", "待人工審核的產銷草案；非採購或排程指令")),
            ]:
                result = await session.call_tool(name, {})
                if result.isError:
                    raise AssertionError(f"{name} 返回錯誤：{result.content}")
                payload = "".join(getattr(item, "text", "") for item in result.content)
                data = json.loads(payload)
                if data[field[0]] != field[1]:
                    raise AssertionError(f"{name} 核對失敗：{field[0]}={data[field[0]]}")
                print(f"{name}：已核對 {field[0]} = {field[1]}")


if __name__ == "__main__":
    asyncio.run(verify())
