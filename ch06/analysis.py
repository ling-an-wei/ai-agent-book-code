"""以明確資料契約完成銷售與財務分析；所有樣本均為合成資料。"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parent
SALES_HEADERS = ("期間", "產品", "銷售額（元）", "銷量（件）", "區域", "渠道")
FINANCE_HEADERS = ("年份", "季度", "營收（萬元）", "成本（萬元）", "淨利（萬元）",
                   "資產（萬元）", "負債（萬元）", "營業現金流（萬元）")
CENT = Decimal("0.01")


def source_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_sheet(path: Path, headers: tuple[str, ...]) -> list[tuple[int, tuple]]:
    if path.suffix.lower() != ".xlsx" or not path.is_file():
        raise ValueError("請提供存在的 .xlsx 工作簿")
    if path.stat().st_size > 2_000_000:
        raise ValueError("本例只讀取不超過 2 MB 的工作簿")
    wb = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        ws = wb.active
        if ws.max_column > 20 or ws.max_row > 10_001:
            raise ValueError("工作簿欄數或列數超出本例上限")
        all_rows = ws.iter_rows(values_only=False)
        first = next(all_rows, None)
        if first is None or tuple(c.value for c in first) != headers:
            raise ValueError("工作表表頭與資料契約不符")
        result = []
        for row_number, cells in enumerate(all_rows, start=2):
            values = tuple(cell.value for cell in cells)
            if all(value is None for value in values):
                continue
            if len(values) != len(headers):
                raise ValueError(f"第 {row_number} 列欄數不符")
            if any(cell.data_type == "f" for cell in cells):
                raise ValueError(f"第 {row_number} 列含公式；請先核對並轉成數值")
            result.append((row_number, values))
        if not result:
            raise ValueError("工作表沒有可分析的資料")
        return result
    finally:
        wb.close()


def _text(value: object, row: int, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 40:
        raise ValueError(f"第 {row} 列的{field}須為 1 至 40 字的文字")
    return value.strip()


def _money(value: object, row: int, field: str, *, allow_negative: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f"第 {row} 列的{field}須為數值，不可空白")
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"第 {row} 列的{field}不是有效數值") from exc
    if not number.is_finite() or number.as_tuple().exponent < -2:
        raise ValueError(f"第 {row} 列的{field}須為有限數值，最多兩位小數")
    if not allow_negative and number < 0:
        raise ValueError(f"第 {row} 列的{field}不可為負數")
    return number


def _int(value: object, row: int, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"第 {row} 列的{field}須為 {minimum} 至 {maximum} 的整數")
    return value


def read_sales(path: Path) -> list[dict]:
    records = []
    for row, values in _read_sheet(path, SALES_HEADERS):
        period = _text(values[0], row, "期間")
        if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", period):
            raise ValueError(f"第 {row} 列期間須為 YYYY-MM")
        amount = _money(values[2], row, "銷售額")
        volume = _int(values[3], row, "銷量", 0, 10_000_000)
        if amount > 0 and volume == 0:
            raise ValueError(f"第 {row} 列銷售額大於零，銷量不可為零")
        records.append({"row": row, "period": period,
                        "product": _text(values[1], row, "產品"),
                        "amount": amount, "volume": volume,
                        "region": _text(values[4], row, "區域"),
                        "channel": _text(values[5], row, "渠道")})
    return records


def read_finance(path: Path) -> list[dict]:
    records = []
    seen = set()
    for row, values in _read_sheet(path, FINANCE_HEADERS):
        year = _int(values[0], row, "年份", 2000, 2100)
        quarter = _int(values[1], row, "季度", 1, 4)
        if (year, quarter) in seen:
            raise ValueError(f"第 {row} 列的季度重複")
        seen.add((year, quarter))
        records.append({"row": row, "year": year, "quarter": quarter,
                        "revenue": _money(values[2], row, "營收"),
                        "cost": _money(values[3], row, "成本"),
                        "profit": _money(values[4], row, "淨利", allow_negative=True),
                        "assets": _money(values[5], row, "資產"),
                        "liabilities": _money(values[6], row, "負債"),
                        "cash_flow": _money(values[7], row, "營業現金流", allow_negative=True)})
    return sorted(records, key=lambda item: (item["year"], item["quarter"]))


def _money_text(value: Decimal) -> str:
    return str(value.quantize(CENT))


def _ratio(numerator: Decimal, denominator: Decimal) -> str | None:
    if denominator == 0:
        return None
    return _money_text(numerator / denominator * 100)


def _group_sales(records: list[dict], key: str) -> list[dict]:
    groups = defaultdict(lambda: {"amount": Decimal(0), "volume": 0, "source_rows": []})
    for item in records:
        group = groups[item[key]]
        group["amount"] += item["amount"]
        group["volume"] += item["volume"]
        group["source_rows"].append(item["row"])
    items = [{"name": name, "amount": _money_text(value["amount"]),
              "volume": value["volume"], "source_rows": value["source_rows"]}
             for name, value in groups.items()]
    if key == "period":
        return sorted(items, key=lambda item: item["name"])
    return sorted(items, key=lambda item: (-Decimal(item["amount"]), item["name"]))


def sales_metrics(path: Path) -> dict:
    records = read_sales(path)
    total_amount = sum((item["amount"] for item in records), Decimal(0))
    total_volume = sum(item["volume"] for item in records)
    months = _group_sales(records, "period")
    return {
        "dataset": "合成銷售資料", "source_file": path.name,
        "sha256": source_hash(path), "row_count": len(records),
        "unit": "元（示例單位，未指定幣別）",
        "amount_total": _money_text(total_amount), "volume_total": total_volume,
        "amount_per_item": _money_text(total_amount / total_volume) if total_volume else None,
        "period": [months[0]["name"], months[-1]["name"]],
        "by_month": months,
        "by_product": _group_sales(records, "product"),
        "by_region": _group_sales(records, "region"),
        "by_channel": _group_sales(records, "channel"),
    }


def finance_metrics(path: Path) -> dict:
    records = read_finance(path)
    revenue = sum((item["revenue"] for item in records), Decimal(0))
    cost = sum((item["cost"] for item in records), Decimal(0))
    profit = sum((item["profit"] for item in records), Decimal(0))
    cash_flow = sum((item["cash_flow"] for item in records), Decimal(0))
    latest = records[-1]
    return {
        "dataset": "合成財務資料", "source_file": path.name,
        "sha256": source_hash(path), "row_count": len(records),
        "unit": "萬元（示例單位，未指定幣別）",
        "period": [f"{records[0]['year']}Q{records[0]['quarter']}",
                   f"{latest['year']}Q{latest['quarter']}"],
        "revenue_total": _money_text(revenue), "cost_total": _money_text(cost),
        "profit_total": _money_text(profit), "cash_flow_total": _money_text(cash_flow),
        "profit_margin_pct": _ratio(profit, revenue),
        "latest_assets": _money_text(latest["assets"]),
        "latest_liabilities": _money_text(latest["liabilities"]),
        "latest_debt_ratio_pct": _ratio(latest["liabilities"], latest["assets"]),
        "latest_source_row": latest["row"],
        "quarters": [{"period": f"{item['year']}Q{item['quarter']}",
                      "revenue": _money_text(item["revenue"]),
                      "profit": _money_text(item["profit"]), "source_row": item["row"]}
                     for item in records],
    }


def metric_definition(metric_id: str) -> dict:
    notes = json.loads((ROOT / "data" / "metric_notes.json").read_text(encoding="utf-8"))
    for item in notes["items"]:
        if item["id"] == metric_id:
            return {"source": notes["source"], **item}
    raise ValueError("找不到指定的指標定義 ID")


def sales_report(metrics: dict) -> str:
    lines = ["合成銷售分析摘要", f"資料：{metrics['source_file']}",
             f"SHA-256：{metrics['sha256']}",
             f"期間：{' 至 '.join(metrics['period'])}；有效列數：{metrics['row_count']}",
             f"單位：{metrics['unit']}",
             f"銷售額合計：{metrics['amount_total']}；銷量合計：{metrics['volume_total']}",
             f"平均每件銷售額：{metrics['amount_per_item'] or '不適用'}（定義 M02）",
             "各月銷售額："]
    for item in metrics["by_month"]:
        lines.append(f"  {item['name']}：{item['amount']}；來源列 {item['source_rows']}")
    lines.append("產品銷售額：")
    for item in metrics["by_product"]:
        lines.append(f"  {item['name']}：{item['amount']}；來源列 {item['source_rows']}")
    for title, key in (("區域銷售額：", "by_region"), ("渠道銷售額：", "by_channel")):
        lines.append(title)
        for item in metrics[key]:
            lines.append(f"  {item['name']}：{item['amount']}；來源列 {item['source_rows']}")
    lines.append("觀察：以上為合成樣本內的加總；沒有退貨、稅額、成本及目標客群資料，不能推定利潤或市場份額。")
    return "\n".join(lines) + "\n"


def finance_report(metrics: dict) -> str:
    lines = ["合成財務分析摘要", f"資料：{metrics['source_file']}",
             f"SHA-256：{metrics['sha256']}",
             f"期間：{' 至 '.join(metrics['period'])}；有效列數：{metrics['row_count']}",
             f"單位：{metrics['unit']}",
             f"營收合計：{metrics['revenue_total']}；成本合計：{metrics['cost_total']}",
             f"淨利合計：{metrics['profit_total']}；營業現金流合計：{metrics['cash_flow_total']}",
             f"淨利率：{metrics['profit_margin_pct'] or '不適用'}%（定義 M03）" if metrics["profit_margin_pct"] is not None else
             "淨利率：不適用（營收為零；定義 M03）",
             f"最新季度資產：{metrics['latest_assets']}；負債：{metrics['latest_liabilities']}；來源列 {metrics['latest_source_row']}",
             f"資產負債率：{metrics['latest_debt_ratio_pct']}%（定義 M04）" if metrics["latest_debt_ratio_pct"] is not None else
             "資產負債率：不適用（資產為零；定義 M04）",
             "觀察：本例只計算已提供的欄位，未核對會計分類、審計調整或行業基準，不構成正式財報。"]
    return "\n".join(lines) + "\n"
