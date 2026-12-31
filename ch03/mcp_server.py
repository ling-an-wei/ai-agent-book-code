"""唯讀 MCP 工具；日程觸發與寫入確認留在 Host 或命令列。"""

from pathlib import Path
import os
from mcp.server.fastmcp import FastMCP

from office import list_tasks, progress_history, due_tasks, report

DB = Path(os.environ.get("OFFICE_DB", Path(__file__).resolve().parent / "office.sqlite3"))
mcp = FastMCP(name="OfficeTasks")


@mcp.tool()
def find_tasks(owner: str = "") -> list[dict]:
    """按負責人精確查詢任務；空字串列出所有任務。"""
    return list_tasks(DB, owner or None)


@mcp.tool()
def task_progress(task_id: int) -> list[dict]:
    """依任務 ID 查詢已記錄的進度。"""
    return progress_history(DB, task_id)


@mcp.tool()
def reminders_due(on_date: str) -> list[dict]:
    """查詢指定日期應提醒的任務；此工具不排程也不寄信。"""
    return due_tasks(DB, on_date)


@mcp.tool()
def progress_report(on_date: str) -> str:
    """以資料庫數值產生進度摘要，不計算掙值指標。"""
    return report(DB, on_date)


if __name__ == "__main__":
    mcp.run()
