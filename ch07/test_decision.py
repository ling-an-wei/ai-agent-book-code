"""核對數值口徑與會造成錯誤決策的資料邊界。"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from decision import DATA, DataError, execution, forecast, incremental, production, zero_based
from model_host import verify_answer


class DecisionTests(unittest.TestCase):
    def test_budget_proposal_is_not_approval(self):
        result = zero_based()
        self.assertEqual(result["申請總額_元"], 850000)
        self.assertEqual(result["建議總額_元"], 650000)
        self.assertEqual(result["待處理差額_元"], 200000)
        self.assertEqual([x["建議額_元"] for x in result["明細"]], [500000, 150000, 0])
        self.assertIn("待人工審核", result["狀態"])

    def test_incremental_uses_prior_actual(self):
        result = incremental()
        self.assertEqual((result["歷史實際總額_元"], result["新年度申請總額_元"]), (650000, 730000))
        self.assertEqual(result["變動率_百分比"], 12.31)

    def test_missing_actual_is_not_zero(self):
        result = execution()
        self.assertIsNone(result["整體執行率_百分比"])
        self.assertEqual(result["實際額已知覆蓋_百分比"], 71.43)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "execution.xlsx"
            shutil.copy2(DATA / "budget_execution.xlsx", path)
            book = load_workbook(path)
            book["執行明細"]["C3"] = 100000
            book.save(path)
            self.assertEqual(execution(path)["整體執行率_百分比"], 71.43)

    def test_forecast_uses_history_order_and_backtest(self):
        result = forecast()
        self.assertEqual(result["樣本月數"], 24)
        self.assertEqual([x["比較筆數"] for x in result["回測"]], [30, 30])
        self.assertEqual([x["月份"] for x in result["預測"]], ["2026-01", "2026-02", "2026-03"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sales.xlsx"
            shutil.copy2(DATA / "sales_history.xlsx", path)
            book = load_workbook(path)
            book["月度銷量"]["A3"] = "2024-01"
            book.save(path)
            with self.assertRaisesRegex(DataError, "月份重複"):
                forecast(path)

    def test_production_balance_and_missing_input(self):
        result = production()
        for item in result["明細"]:
            self.assertEqual(item["期初庫存_件"] + item["建議生產_件"] + item["未滿足需求_件"],
                             item["情境需求_件"] + item["期末庫存_件"])
        self.assertEqual(result["明細"][1]["情境係數"], 1.1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            config = json.loads((DATA / "production_config.json").read_text(encoding="utf-8"))
            config["每月產能上限（件）"] = 60
            path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            limited = production(DATA / "sales_history.xlsx", path)["明細"]
            self.assertEqual(limited[0]["安全庫存缺口_件"], 16)
            self.assertEqual(limited[1]["未滿足需求_件"], 36)
        with self.assertRaises(DataError):
            production(Path("missing_sales.xlsx"), DATA / "production_config.json")

    def test_formula_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "budget.xlsx"
            shutil.copy2(DATA / "budget_zero_based.xlsx", path)
            book = load_workbook(path)
            book["預算申請"]["D2"] = "=100000+400000"
            book.save(path)
            with self.assertRaisesRegex(DataError, "含公式"):
                zero_based(path)

    def test_safety_stock_does_not_force_unneeded_production(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            config = json.loads((DATA / "production_config.json").read_text(encoding="utf-8"))
            config["期初庫存（件）"] = 10000
            path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            result = production(DATA / "sales_history.xlsx", path)
            self.assertEqual([x["建議生產_件"] for x in result["明細"]], [0, 0, 0])

    def test_model_answer_preserves_budget_approval_boundary(self):
        data = zero_based()
        verify_answer("proposal", "合成資料：R02 建議 150000 元，尚未核准。", data)
        with self.assertRaises(ValueError):
            verify_answer("proposal", "合成資料：R02 已核准 150000 元。", data)

    def test_model_answer_distinguishes_coverage_from_execution(self):
        data = execution()
        verify_answer("execution", "合成資料：實際額缺漏，整體執行率不適用；已知資料覆蓋 71.43%。", data)
        with self.assertRaises(ValueError):
            verify_answer("execution", "合成資料：整體執行率 71.43%。", data)


if __name__ == "__main__":
    unittest.main()
