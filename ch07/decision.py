"""第 7 章的可核對決策草案；所有輸入都是本機合成資料。"""

import hashlib
import json
import math
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
LIMIT = 2_000_000


class DataError(ValueError):
    """輸入不符合本章資料契約。"""


def _digest(path: Path) -> str:
    if not path.is_file() or path.stat().st_size > LIMIT:
        raise DataError(f"檔案不存在或超過 {LIMIT} 位元組：{path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sheet(path: Path, name: str, headers: list[str]) -> list[tuple]:
    _digest(path)
    book = load_workbook(path, read_only=True, data_only=False)
    try:
        if name not in book.sheetnames:
            raise DataError(f"缺少工作表：{name}")
        rows = list(book[name].iter_rows(values_only=True))
    finally:
        book.close()
    if not rows or list(rows[0]) != headers:
        raise DataError(f"{name} 表頭與資料契約不符")
    if len(rows) < 2:
        raise DataError(f"{name} 沒有資料列")
    for index, row in enumerate(rows[1:], 2):
        if len(row) != len(headers):
            raise DataError(f"{name} 第 {index} 列欄數與表頭不符")
        if any(isinstance(cell, str) and cell.startswith("=") for cell in row):
            raise DataError(f"{name} 第 {index} 列含公式；請先核對並轉為數值")
        if all(cell is None for cell in row):
            raise DataError(f"{name} 第 {index} 列為空白")
    return [(index, *row) for index, row in enumerate(rows[1:], 2)]


def _amount(value, label: str, *, allow_zero: bool = True) -> int:
    if isinstance(value, bool) or value is None:
        raise DataError(f"{label} 必須是非負整數，不可空白")
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise DataError(f"{label} 不是數值") from error
    if not number.is_finite() or number != number.to_integral_value() or number < 0:
        raise DataError(f"{label} 必須是非負整數")
    if not allow_zero and number == 0:
        raise DataError(f"{label} 必須大於零")
    return int(number)


def _text(value, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DataError(f"{label} 不可空白")
    return value.strip()


def zero_based(path: Path = DATA / "budget_zero_based.xlsx") -> dict:
    control = _sheet(path, "預算控制", ["年度", "總額上限（元）", "保留額（元）"])
    if len(control) != 1:
        raise DataError("預算控制只能有一列")
    _, year, cap, reserve = control[0]
    year = _amount(year, "年度", allow_zero=False)
    cap = _amount(cap, "總額上限（元）", allow_zero=False)
    reserve = _amount(reserve, "保留額（元）")
    if reserve > cap:
        raise DataError("保留額不可超過總額上限")
    rows = _sheet(path, "預算申請", ["申請編號", "部門", "項目", "申請額（元）", "優先序", "可拆分", "最低可行額（元）", "理由"])
    requests, seen_ids, seen_priorities = [], set(), set()
    for index, key, department, project, wanted, priority, split, minimum, reason in rows:
        key, department, project = (_text(v, f"第 {index} 列文字") for v in (key, department, project))
        wanted = _amount(wanted, f"第 {index} 列申請額", allow_zero=False)
        priority = _amount(priority, f"第 {index} 列優先序", allow_zero=False)
        minimum = _amount(minimum, f"第 {index} 列最低可行額", allow_zero=False)
        reason = _text(reason, f"第 {index} 列理由")
        if key in seen_ids or priority in seen_priorities or split not in ("是", "否"):
            raise DataError(f"第 {index} 列編號、優先序或可拆分欄位無效")
        if minimum > wanted or (split == "否" and minimum != wanted):
            raise DataError(f"第 {index} 列最低可行額不符")
        seen_ids.add(key)
        seen_priorities.add(priority)
        requests.append(dict(來源列=index, 申請編號=key, 部門=department, 項目=project, 申請額_元=wanted,
                             優先序=priority, 可拆分=split == "是", 最低可行額_元=minimum, 理由=reason))
    remaining = cap - reserve
    output = []
    for request in sorted(requests, key=lambda x: x["優先序"]):
        wanted, minimum = request["申請額_元"], request["最低可行額_元"]
        proposed = wanted if remaining >= wanted else (remaining if request["可拆分"] and remaining >= minimum else 0)
        remaining -= proposed
        output.append({**request, "建議額_元": proposed, "待處理差額_元": wanted - proposed})
    return {"資料性質": "合成樣本", "狀態": "待人工審核；非核准額", "年度": year, "來源_SHA256": _digest(path),
            "總額上限_元": cap, "保留額_元": reserve, "可配置額_元": cap - reserve,
            "申請總額_元": sum(item["申請額_元"] for item in output),
            "建議總額_元": sum(item["建議額_元"] for item in output),
            "待處理差額_元": sum(item["待處理差額_元"] for item in output), "剩餘可配置額_元": remaining,
            "方法限制": "按優先序逐項處理的示例，並非全域最優配置", "明細": output}


def incremental(path: Path = DATA / "budget_incremental.xlsx") -> dict:
    old = _sheet(path, "歷史實際", ["年度", "部門", "項目", "實際額（元）"])
    new = _sheet(path, "新年度申請", ["年度", "部門", "項目", "申請額（元）"])
    old_map, new_map = {}, {}
    for target, rows, amount_name in [(old_map, old, "歷史實際額"), (new_map, new, "新年度申請額")]:
        for index, year, department, project, amount in rows:
            key = (_amount(year, f"第 {index} 列年度", allow_zero=False),
                   _text(department, f"第 {index} 列部門"), _text(project, f"第 {index} 列項目"))
            if key in target:
                raise DataError(f"重複的部門及項目：{key}")
            target[key] = (_amount(amount, f"第 {index} 列{amount_name}"), index)
    old_years, new_years = {key[0] for key in old_map}, {key[0] for key in new_map}
    if len(old_years) != 1 or len(new_years) != 1 or next(iter(new_years)) != next(iter(old_years)) + 1:
        raise DataError("歷史實際與新年度申請須為連續的單一年份")
    old_year, new_year = next(iter(old_years)), next(iter(new_years))
    if {key[1:] for key in old_map} != {key[1:] for key in new_map}:
        raise DataError("兩年的部門與項目不完全對應；需先人工核對")
    details = []
    for department, project in sorted({key[1:] for key in old_map}):
        actual, source_old = old_map[(old_year, department, project)]
        request, source_new = new_map[(new_year, department, project)]
        details.append({"部門": department, "項目": project, "歷史實際額_元": actual, "新年度申請額_元": request,
                        "差額_元": request - actual, "變動率_百分比": round((request - actual) / actual * 100, 2) if actual else None,
                        "來源列": [source_old, source_new]})
    total_old, total_new = sum(x["歷史實際額_元"] for x in details), sum(x["新年度申請額_元"] for x in details)
    return {"資料性質": "合成樣本", "狀態": "申請比較；非核准額", "基準年度": old_year, "申請年度": new_year,
            "基準口徑": "前一年實際額", "來源_SHA256": _digest(path), "歷史實際總額_元": total_old,
            "新年度申請總額_元": total_new, "變動率_百分比": round((total_new - total_old) / total_old * 100, 2) if total_old else None,
            "明細": details}


def execution(path: Path = DATA / "budget_execution.xlsx") -> dict:
    period = _sheet(path, "執行期間", ["截至日期", "年度"])
    if len(period) != 1:
        raise DataError("執行期間只能有一列")
    _, end, year = period[0]
    try:
        end_date = date.fromisoformat(_text(end, "截至日期"))
    except ValueError as error:
        raise DataError("截至日期須為 YYYY-MM-DD") from error
    if end_date.year != _amount(year, "年度", allow_zero=False):
        raise DataError("截至日期與年度不符")
    rows = _sheet(path, "執行明細", ["部門", "核准額（元）", "實際額（元）"])
    details, seen = [], set()
    for index, department, approved, actual in rows:
        department = _text(department, f"第 {index} 列部門")
        if department in seen:
            raise DataError(f"重複部門：{department}")
        seen.add(department)
        approved = _amount(approved, f"第 {index} 列核准額")
        actual = None if actual is None else _amount(actual, f"第 {index} 列實際額")
        details.append({"來源列": index, "部門": department, "核准額_元": approved, "實際額_元": actual,
                        "執行率_百分比": round(actual / approved * 100, 2) if actual is not None and approved else None})
    approved_total = sum(x["核准額_元"] for x in details)
    complete = all(x["實際額_元"] is not None for x in details)
    return {"資料性質": "合成樣本", "截至日期": end_date.isoformat(), "來源_SHA256": _digest(path),
            "核准總額_元": approved_total, "實際額已知覆蓋_百分比": round(sum(x["核准額_元"] for x in details if x["實際額_元"] is not None) / approved_total * 100, 2) if approved_total else None,
            "實際總額_元": sum(x["實際額_元"] for x in details) if complete else None,
            "整體執行率_百分比": round(sum(x["實際額_元"] for x in details) / approved_total * 100, 2) if complete and approved_total else None,
            "狀態": "完整" if complete else "實際額缺漏；整體執行率不適用", "明細": details}


def _month_number(value: str) -> int:
    if not isinstance(value, str) or len(value) != 7 or value[4] != "-" or not value[:4].isdigit() or not value[5:].isdigit():
        raise DataError("月份須為 YYYY-MM")
    year, month = int(value[:4]), int(value[5:])
    if not 1 <= month <= 12:
        raise DataError("月份超出 1 至 12")
    return year * 12 + month - 1


def _month_label(number: int) -> str:
    return f"{number // 12:04d}-{number % 12 + 1:02d}"


def _predict(values: list[int], last_month: int, horizon: int, method: str) -> list[float]:
    history = list(values)
    output = []
    for step in range(1, horizon + 1):
        if method == "近三月平均":
            estimate = sum(history[-3:]) / 3
        else:
            target = last_month + step
            source = target - 12
            offset = source - (last_month - len(values) + 1)
            if offset < 0 or offset >= len(values):
                raise DataError("同月去年基線需要至少 12 個月的歷史值")
            estimate = float(values[offset])
        output.append(estimate)
        history.append(estimate)
    return output


def forecast(path: Path = DATA / "sales_history.xlsx", horizon: int = 3) -> dict:
    rows = _sheet(path, "月度銷量", ["月份", "產品", "銷量（件）"])
    history = []
    for index, month, product, quantity in rows:
        history.append((_month_number(month), _text(product, f"第 {index} 列產品"),
                        _amount(quantity, f"第 {index} 列銷量"), index))
    if {item[1] for item in history} != {"產品 A"}:
        raise DataError("本例只接受產品 A 的月度樣本")
    if len(history) < 24 or len(history) > 60:
        raise DataError("本例需要 24 至 60 個連續月份")
    numbers = [item[0] for item in history]
    if numbers != list(range(numbers[0], numbers[0] + len(numbers))):
        raise DataError("月份重複、遺漏或排序錯誤")
    values = [item[2] for item in history]
    if not isinstance(horizon, int) or horizon < 1 or horizon > 3:
        raise DataError("預測期數限 1 至 3 個月")
    methods = ["近三月平均", "去年同月"]
    origins = list(range(12, len(values) - horizon + 1))
    scores = []
    for method in methods:
        absolute_errors, actual_total = [], 0
        for origin in origins:
            predictions = _predict(values[:origin], numbers[origin - 1], horizon, method)
            actuals = values[origin:origin + horizon]
            absolute_errors.extend(abs(predicted - actual) for predicted, actual in zip(predictions, actuals))
            actual_total += sum(actuals)
        scores.append({"方法": method, "回測起點數": len(origins), "比較筆數": len(absolute_errors),
                       "MAE_件": round(sum(absolute_errors) / len(absolute_errors), 2),
                       "WAPE_百分比": round(sum(absolute_errors) / actual_total * 100, 2) if actual_total else None,
                       "誤差總和_件": round(sum(absolute_errors), 4)})
    selected = min(scores, key=lambda x: (x["誤差總和_件"], methods.index(x["方法"])))
    predictions = _predict(values, numbers[-1], horizon, selected["方法"])
    return {"資料性質": "合成樣本", "產品": "產品 A", "來源_SHA256": _digest(path),
            "歷史期間": [_month_label(numbers[0]), _month_label(numbers[-1])], "樣本月數": len(values),
            "回測": scores, "選用方法": selected["方法"], "選用規則": "三步滾動回測的 MAE 最小；相同時選近三月平均",
            "預測": [{"月份": _month_label(numbers[-1] + step), "基線銷量_件": round(value, 2)} for step, value in enumerate(predictions, 1)],
            "限制": "基線不是信賴區間；回測樣本小且測試窗口重疊"}


def production(sales_path: Path = DATA / "sales_history.xlsx", config_path: Path = DATA / "production_config.json") -> dict:
    prediction = forecast(sales_path)
    _digest(config_path)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    expected = {"產品", "預測期數", "期初庫存（件）", "目標安全庫存（件）", "每月產能上限（件）", "材料成本（元／件）", "工時（小時／件）", "每人工時（小時／月）", "情境調整"}
    if set(config) != expected or config["產品"] != prediction["產品"] or config["預測期數"] != 3:
        raise DataError("生產設定欄位、產品或預測期數不符")
    opening = _amount(config["期初庫存（件）"], "期初庫存")
    safety = _amount(config["目標安全庫存（件）"], "目標安全庫存")
    capacity = _amount(config["每月產能上限（件）"], "每月產能上限", allow_zero=False)
    unit_cost = _amount(config["材料成本（元／件）"], "材料成本")
    try:
        hours = Decimal(str(config["工時（小時／件）"]))
        worker_hours = Decimal(str(config["每人工時（小時／月）"]))
    except InvalidOperation as error:
        raise DataError("工時設定不是數值") from error
    if not hours.is_finite() or hours < 0 or not worker_hours.is_finite() or worker_hours <= 0:
        raise DataError("工時設定無效")
    factors = config["情境調整"]
    if not isinstance(factors, dict) or any(month not in [item["月份"] for item in prediction["預測"]] for month in factors):
        raise DataError("情境月份不在預測期間")
    output = []
    for item in prediction["預測"]:
        month = item["月份"]
        try:
            factor = Decimal(str(factors.get(month, 1)))
        except InvalidOperation as error:
            raise DataError("情境係數不是數值") from error
        if not factor.is_finite() or factor <= 0 or factor > 2:
            raise DataError("情境係數須大於零且不超過二")
        demand = math.ceil(Decimal(str(item["基線銷量_件"])) * factor)
        required = max(0, demand + safety - opening)
        proposed = min(required, capacity)
        available = opening + proposed
        shortage = max(0, demand - available)
        closing = max(0, available - demand)
        output.append({"月份": month, "期初庫存_件": opening, "基線銷量_件": item["基線銷量_件"],
                       "情境係數": float(factor), "情境需求_件": demand, "建議生產_件": proposed,
                       "產能上限_件": capacity, "期末庫存_件": closing, "未滿足需求_件": shortage,
                       "安全庫存缺口_件": max(0, safety - closing), "材料成本估計_元": proposed * unit_cost,
                       "估計工時_小時": float(hours * proposed),
                       "等效人力_FTE": round(float(hours * proposed / worker_hours), 2)})
        opening = closing
    return {"資料性質": "合成樣本", "狀態": "待人工審核的產銷草案；非採購或排程指令",
            "預測來源_SHA256": prediction["來源_SHA256"], "設定來源_SHA256": _digest(config_path),
            "選用預測基線": prediction["選用方法"], "情境調整": factors, "明細": output,
            "限制": "材料費與等效人力只是估計；未計交期、良率、批量、現金流與實際排班"}
