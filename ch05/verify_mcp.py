"""使用真實 stdio MCP 連線核對七項工具及一筆寫入。"""

import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from research import seed


ROOT = Path(__file__).resolve().parent


async def verify() -> None:
    with TemporaryDirectory() as folder:
        db = Path(folder) / "research.sqlite3"
        seed(db)
        params = StdioServerParameters(
            command=sys.executable, args=[str(ROOT / "mcp_server.py")],
            env={**os.environ, "RESEARCH_DB": str(db)},
        )
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                listed = await session.list_tools()
                expected = {"record_feedback", "feedback_summary", "compare_periods",
                            "topic_groups", "respondent_summary", "compare_products",
                            "review_candidates"}
                names = {tool.name for tool in listed.tools}
                if names != expected:
                    raise AssertionError(f"工具清單不符：{names}")
                print(f"MCP 連線成功；工具清單：{len(names)} 項")
                probes = [
                    ("feedback_summary", {"start": "2026-11-01", "end": "2026-11-14"}, "feedback_count"),
                    ("compare_periods", {"first_start": "2026-11-01", "first_end": "2026-11-07",
                                         "second_start": "2026-11-08", "second_end": "2026-11-14"}, "count_difference"),
                    ("topic_groups", {"start": "2026-11-01", "end": "2026-11-14"}, "feedback_ids"),
                    ("respondent_summary", {"respondent_id": "U01"}, "F05"),
                    ("compare_products", {"product_ids": ["P01", "P02"]}, "合成產品型錄 v1"),
                    ("review_candidates", {"start": "2026-11-01", "end": "2026-11-14", "minimum": 2}, "F09"),
                    ("record_feedback", {"feedback_id": "F11", "respondent_id": "U09", "channel": "問卷",
                                         "submitted_on": "2026-11-14", "topic": "搜尋", "sentiment": "中性",
                                         "note": "希望搜尋結果標出來源"}, "已記錄"),
                ]
                for name, arguments, marker in probes:
                    result = await session.call_tool(name, arguments)
                    payload = "\n".join(item.text for item in result.content if hasattr(item, "text"))
                    if result.isError or marker not in payload:
                        raise AssertionError(f"{name} 結果不符：{payload}")
                    print(f"{name}：已核對")
                result = await session.call_tool("feedback_summary", {"start": "2026-11-01", "end": "2026-11-14"})
                payload = "\n".join(item.text for item in result.content if hasattr(item, "text"))
                if result.isError or '"feedback_count":11' not in payload.replace(" ", ""):
                    raise AssertionError(f"MCP 寫入後的統計不符：{payload}")
                print("寫入後重新查詢：11 筆（已核對）")


if __name__ == "__main__":
    asyncio.run(verify())
