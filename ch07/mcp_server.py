"""公開四項唯讀 MCP 工具；服務本身不是 Agent，也不批准決策。"""

from mcp.server.fastmcp import FastMCP

from decision import DATA, execution, forecast, production, zero_based


mcp = FastMCP(name="DecisionDrafts")


@mcp.tool()
def budget_proposal() -> dict:
    """以合成申請表計算零基預算建議額；所有結果待人工審核。"""
    return zero_based(DATA / "budget_zero_based.xlsx")


@mcp.tool()
def budget_execution() -> dict:
    """檢查合成預算執行表；缺漏的實際額不視為零。"""
    return execution(DATA / "budget_execution.xlsx")


@mcp.tool()
def sales_forecast() -> dict:
    """比較兩個月度銷量基線的滾動回測，再產生三個月預測。"""
    return forecast(DATA / "sales_history.xlsx")


@mcp.tool()
def production_draft() -> dict:
    """從預測及明示情境係數製作產銷草案，不執行採購或排程。"""
    return production(DATA / "sales_history.xlsx", DATA / "production_config.json")


if __name__ == "__main__":
    mcp.run()
