"""以本機合成資料公開唯讀分析工具；工具不會自行編排任務。"""

from mcp.server.fastmcp import FastMCP

from analysis import ROOT, finance_metrics, metric_definition, sales_metrics


mcp = FastMCP(name="AnalysisWorkbook")


@mcp.tool()
def sales_overview() -> dict:
    """核對本章合成銷售工作簿，返回加總、分組與來源列。"""
    return sales_metrics(ROOT / "data" / "sales_sample.xlsx")


@mcp.tool()
def finance_overview() -> dict:
    """核對本章合成財務工作簿，返回期間指標與最新季度餘額。"""
    return finance_metrics(ROOT / "data" / "finance_sample.xlsx")


@mcp.tool()
def read_metric_definition(metric_id: str) -> dict:
    """以 M01 至 M04 的 ID 讀取本章指標定義與來源。"""
    return metric_definition(metric_id)


if __name__ == "__main__":
    mcp.run()
