"""唯讀查詢入口，用於展示變更的潛在影響範圍。"""

from .orders import create_order


def preview_report() -> dict:
    return create_order("u01", "p01", 1)
