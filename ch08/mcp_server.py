"""公開分析本章虛構商店範例專案的五項唯讀工具；MCP Server 不是 Agent。"""

from mcp.server.fastmcp import FastMCP

from analysis import analyze
from shared.report_generator import structure_draft


mcp = FastMCP(name="CodeStructureSample")


def _result(key: str) -> dict:
    report = analyze()
    return {"快照_SHA256": report["快照_SHA256"], "狀態": report["狀態"],
            "失敗": report["掃描"]["失敗"], "結果": report[key]}


@mcp.tool()
def code_overview() -> dict:
    """顯示虛構商店範例專案的掃描覆蓋、來源雜湊與模組清單。"""
    result = analyze()
    return {key: result[key] for key in ("快照_SHA256", "狀態", "掃描", "模組明細")}


@mcp.tool()
def module_dependencies() -> dict:
    """回傳靜態 import 邊、循環群組及可能受影響的模組。"""
    return _result("依賴")


@mcp.tool()
def function_call_sites() -> dict:
    """查詢 get_user 的定義、可對應呼叫位置及同名歧義。"""
    return _result("呼叫查詢_get_user")


@mcp.tool()
def maintenance_signals() -> dict:
    """回傳教學門檻下的複雜度、跨度和控制深度提示；不打品質分數。"""
    return _result("維護提示")


@mcp.tool()
def structure_document() -> dict:
    """回傳待人工核對的 Markdown 結構草稿；不宣稱完整架構。"""
    result = analyze()
    return {"快照_SHA256": result["快照_SHA256"], "狀態": result["狀態"],
            "失敗": result["掃描"]["失敗"], "文件": structure_draft(result)}


if __name__ == "__main__":
    mcp.run()
