"""產品研究的 MCP 工具服務；工具本身不會自主規劃任務。"""

import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from research import (
    compare_periods as compare_periods_data,
    compare_products as compare_products_data,
    feedback_summary as feedback_summary_data,
    record_feedback as record_feedback_data,
    respondent_summary as respondent_summary_data,
    review_candidates as review_candidates_data,
    topic_groups as topic_groups_data,
)


DB = Path(os.environ.get("RESEARCH_DB", Path(__file__).resolve().parent / "research.sqlite3"))
mcp = FastMCP(name="ProductResearch")


@mcp.tool()
def record_feedback(feedback_id: str, respondent_id: str, channel: str,
                    submitted_on: str, topic: str, sentiment: str, note: str) -> dict:
    """記錄呼叫端提交的一筆回饋；來源限客服、問卷、訪談，授權須由呼叫端確認。"""
    return record_feedback_data(DB, locals())


@mcp.tool()
def feedback_summary(start: str, end: str) -> dict:
    """統計指定日期內的回饋筆數、受訪者數及分類；不推定滿意度。"""
    return feedback_summary_data(DB, start, end)


@mcp.tool()
def compare_periods(first_start: str, first_end: str, second_start: str, second_end: str) -> dict:
    """比較兩個等長且不重疊的期間，只報告已記錄樣本的差異。"""
    return compare_periods_data(DB, first_start, first_end, second_start, second_end)


@mcp.tool()
def topic_groups(start: str, end: str) -> list[dict]:
    """依回饋主題分組，保留回饋 ID；不是使用者畫像。"""
    return topic_groups_data(DB, start, end)


@mcp.tool()
def respondent_summary(respondent_id: str) -> dict:
    """以代碼化識別碼查詢已記錄的主題與標籤，不返回回饋全文。"""
    return respondent_summary_data(DB, respondent_id)


@mcp.tool()
def compare_products(product_ids: list[str]) -> dict:
    """從合成型錄讀取 2 至 3 個虛構產品的功能欄位與資料日期。"""
    return compare_products_data(product_ids)


@mcp.tool()
def review_candidates(start: str, end: str, minimum: int = 2) -> list[dict]:
    """按負面回饋筆數列出待核查主題；不預測留存或需求。"""
    return review_candidates_data(DB, start, end, minimum)


if __name__ == "__main__":
    mcp.run()
