"""重建本章的兩份合成 Excel；預設不覆蓋現有檔案。"""

from argparse import ArgumentParser
from pathlib import Path

from openpyxl import Workbook


ROOT = Path(__file__).resolve().parent

SALES_ROWS = [
    ["2025-01", "產品 A", 120000, 600, "華東", "線上"],
    ["2025-01", "產品 B", 95000, 475, "華南", "線下"],
    ["2025-01", "產品 C", 78000, 390, "華北", "分銷"],
    ["2025-02", "產品 A", 135000, 675, "華東", "線上"],
    ["2025-02", "產品 B", 102000, 510, "華南", "線下"],
    ["2025-02", "產品 C", 85000, 425, "華北", "分銷"],
    ["2025-03", "產品 A", 150000, 750, "華南", "線上"],
    ["2025-03", "產品 B", 110000, 550, "華東", "線下"],
    ["2025-03", "產品 C", 92000, 460, "華北", "分銷"],
]
FINANCE_ROWS = [
    [2025, 1, 50000, 35000, 8000, 200000, 80000, 6000],
    [2025, 2, 55000, 38000, 9000, 210000, 82000, 6500],
    [2025, 3, 58000, 40000, 10000, 220000, 85000, 7000],
]


def make_samples(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        ("sales_sample.xlsx", "銷售資料",
         ["期間", "產品", "銷售額（元）", "銷量（件）", "區域", "渠道"], SALES_ROWS),
        ("finance_sample.xlsx", "財務資料",
         ["年份", "季度", "營收（萬元）", "成本（萬元）", "淨利（萬元）",
          "資產（萬元）", "負債（萬元）", "營業現金流（萬元）"], FINANCE_ROWS),
    ]
    paths = [output_dir / name for name, *_ in specs]
    if any(path.exists() for path in paths):
        raise FileExistsError("目標檔案已存在；請選另一個輸出目錄，避免覆蓋修改過的樣本")
    for (name, sheet_name, headers, rows), path in zip(specs, paths):
        wb = Workbook()
        ws = wb.active
        ws.title = sheet_name
        ws.append(headers)
        for row in rows:
            ws.append(row)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 18
        wb.save(path)
    return paths


if __name__ == "__main__":
    parser = ArgumentParser(description="產生本章合成銷售及財務工作簿")
    parser.add_argument("--output", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    try:
        for file in make_samples(args.output):
            print(f"已建立：{file.name}")
    except FileExistsError as exc:
        parser.exit(2, f"輸入錯誤：{exc}\n")
