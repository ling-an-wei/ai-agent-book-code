"""以暫存合成資料啟動 MCP 服務，逐一呼叫四項唯讀工具。"""

import asyncio
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from office import create_task, record_progress


ROOT = Path(__file__).resolve().parent


async def verify() -> None:
    sample = {
        "title": "競品調研", "owner": "王小安",
        "start_date": "2027-01-04", "due_date": "2027-01-18",
        "timezone": "Asia/Taipei", "budget": 8000,
        "frequency": "daily", "recipient": "xiaonan@example.invalid",
    }
    with TemporaryDirectory() as folder:
        db = Path(folder) / "office.sqlite3"
        task_id = create_task(db, sample)
        record_progress(db, task_id, 40, "完成初步訪談", "verify-001", "2027-01-05")
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(ROOT / "mcp_server.py")],
            env={**os.environ, "OFFICE_DB": str(db)},
        )
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                expected = {"find_tasks", "task_progress", "reminders_due", "progress_report"}
                if names != expected:
                    raise AssertionError(f"工具清單不符：{names}")
                print("MCP 連線成功；工具清單：4 項")
                probes = [
                    ("find_tasks", {"owner": "王小安"}, "競品調研"),
                    ("task_progress", {"task_id": task_id}, "40"),
                    ("reminders_due", {"on_date": "2027-01-05"}, "競品調研"),
                    ("progress_report", {"on_date": "2027-01-05"}, "40%"),
                ]
                for name, arguments, expected_text in probes:
                    result = await session.call_tool(name, arguments)
                    payload = "\n".join(item.text for item in result.content if hasattr(item, "text"))
                    if result.isError or expected_text not in payload:
                        raise AssertionError(f"{name} 呼叫結果不符：{payload}")
                    print(f"{name}：{expected_text}（已核對）")


if __name__ == "__main__":
    asyncio.run(verify())
