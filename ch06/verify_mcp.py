"""真正啟動 stdio MCP Server 並核對三項工具的回傳。"""

import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


ROOT = Path(__file__).resolve().parent


async def verify() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "mcp_server.py")],
        env=dict(os.environ),
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            listed = await session.list_tools()
            names = {tool.name for tool in listed.tools}
            expected = {"sales_overview", "finance_overview", "read_metric_definition"}
            if names != expected:
                raise AssertionError(f"工具清單不符：{names}")
            print(f"MCP 連線成功；工具清單：{len(names)} 項")
            probes = [
                ("sales_overview", {}, '"amount_total":"967000.00"'),
                ("finance_overview", {}, '"revenue_total":"163000.00"'),
                ("read_metric_definition", {"metric_id": "M04"}, '"id":"M04"'),
            ]
            for name, arguments, marker in probes:
                result = await session.call_tool(name, arguments)
                payload = "".join(getattr(item, "text", "") for item in result.content)
                if result.isError or marker not in payload.replace(" ", ""):
                    raise AssertionError(f"{name} 結果不符：{payload}")
                print(f"{name}：已核對")


if __name__ == "__main__":
    asyncio.run(verify())
