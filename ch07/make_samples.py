"""建立第 7 章的合成工作簿；拒絕覆蓋現有樣本。"""

import argparse
import json
from pathlib import Path

from openpyxl import Workbook


def save_book(path: Path, sheets: dict[str, list[list]]) -> None:
    if path.exists():
        raise FileExistsError(f"拒絕覆蓋：{path}")
    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        page = book.create_sheet(name)
        for row in rows:
            page.append(row)
    book.save(path)


def make_samples(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    save_book(output / "budget_zero_based.xlsx", {
        "預算控制": [["年度", "總額上限（元）", "保留額（元）"], [2026, 700000, 50000]],
        "預算申請": [
            ["申請編號", "部門", "項目", "申請額（元）", "優先序", "可拆分", "最低可行額（元）", "理由"],
            ["R01", "研發部", "新產品 A 人力", 500000, 1, "否", 500000, "完成既定開發工作"],
            ["R02", "銷售部", "市場推廣", 200000, 2, "是", 100000, "進行分期推廣"],
            ["R03", "資訊部", "系統更新", 150000, 3, "否", 150000, "替換舊設備"],
        ],
    })
    save_book(output / "budget_incremental.xlsx", {
        "歷史實際": [["年度", "部門", "項目", "實際額（元）"], [2025, "研發部", "人力", 500000], [2025, "銷售部", "推廣", 150000]],
        "新年度申請": [["年度", "部門", "項目", "申請額（元）"], [2026, "研發部", "人力", 550000], [2026, "銷售部", "推廣", 180000]],
    })
    save_book(output / "budget_execution.xlsx", {
        "執行期間": [["截至日期", "年度"], ["2025-10-31", 2025]],
        "執行明細": [["部門", "核准額（元）", "實際額（元）"], ["研發部", 500000, 400000], ["銷售部", 200000, None]],
    })
    months_2024 = [90, 95, 105, 110, 100, 98, 100, 120, 115, 130, 125, 140]
    months_2025 = [96, 100, 111, 118, 110, 105, 106, 126, 120, 138, 130, 150]
    sales = [["月份", "產品", "銷量（件）"]]
    for year, values in [(2024, months_2024), (2025, months_2025)]:
        sales.extend([[f"{year}-{month:02d}", "產品 A", value] for month, value in enumerate(values, 1)])
    save_book(output / "sales_history.xlsx", {"月度銷量": sales})
    config = {
        "產品": "產品 A", "預測期數": 3, "期初庫存（件）": 50,
        "目標安全庫存（件）": 30, "每月產能上限（件）": 150,
        "材料成本（元／件）": 50, "工時（小時／件）": 0.4,
        "每人工時（小時／月）": 160,
        "情境調整": {"2026-02": 1.10},
    }
    path = output / "production_config.json"
    if path.exists():
        raise FileExistsError(f"拒絕覆蓋：{path}")
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "data")
    make_samples(parser.parse_args().output)
