"""檢查計算結果與會造成誤導的輸入邊界。"""

import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from analysis import ROOT, finance_metrics, read_finance, read_sales, sales_metrics
from chart_svg import render_sales_svg
from make_samples import make_samples
from model_host import verify_answer


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def copy_and_change(self, name, cell, value):
        source = ROOT / "data" / name
        target = self.folder / name
        wb = load_workbook(source)
        wb.active[cell] = value
        wb.save(target)
        wb.close()
        return target

    def test_sales_sample_and_lineage(self):
        result = sales_metrics(ROOT / "data" / "sales_sample.xlsx")
        self.assertEqual(result["amount_total"], "967000.00")
        self.assertEqual(result["volume_total"], 4835)
        self.assertEqual([x["amount"] for x in result["by_month"]],
                         ["293000.00", "322000.00", "352000.00"])
        self.assertEqual(result["by_product"][0]["source_rows"], [2, 5, 8])
        self.assertEqual(sum(len(x["source_rows"]) for x in result["by_region"]), 9)

    def test_finance_sample_and_latest_balance(self):
        result = finance_metrics(ROOT / "data" / "finance_sample.xlsx")
        self.assertEqual(result["revenue_total"], "163000.00")
        self.assertEqual(result["profit_total"], "27000.00")
        self.assertEqual(result["profit_margin_pct"], "16.56")
        self.assertEqual(result["latest_debt_ratio_pct"], "38.64")
        self.assertEqual(result["latest_source_row"], 4)

    def test_sales_rejects_missing_value_and_formula(self):
        for value in (None, "=SUM(C3:C4)"):
            with self.subTest(value=value):
                path = self.copy_and_change("sales_sample.xlsx", "C2", value)
                with self.assertRaises(ValueError):
                    read_sales(path)

    def test_sales_rejects_period_and_zero_volume(self):
        for cell, value in (("A2", "2025-13"), ("D2", 0)):
            with self.subTest(cell=cell):
                path = self.copy_and_change("sales_sample.xlsx", cell, value)
                with self.assertRaises(ValueError):
                    read_sales(path)

    def test_finance_rejects_repeated_quarter(self):
        path = self.copy_and_change("finance_sample.xlsx", "B3", 1)
        with self.assertRaises(ValueError):
            read_finance(path)

    def test_finance_zero_denominator_is_not_zero_percent(self):
        target = self.folder / "finance_sample.xlsx"
        wb = load_workbook(ROOT / "data" / "finance_sample.xlsx")
        for row in (2, 3, 4):
            wb.active[f"C{row}"] = 0
        wb.active["F4"] = 0
        wb.save(target)
        wb.close()
        result = finance_metrics(target)
        self.assertIsNone(result["profit_margin_pct"])
        self.assertIsNone(result["latest_debt_ratio_pct"])

    def test_svg_uses_computed_values_without_script(self):
        result = sales_metrics(ROOT / "data" / "sales_sample.xlsx")
        target = self.folder / "chart.svg"
        render_sales_svg(result, target)
        content = target.read_text(encoding="utf-8")
        self.assertIn("<polyline", content)
        self.assertIn("<rect", content)
        self.assertNotIn("<script", content)

    def test_generator_uses_target_directory_and_refuses_overwrite(self):
        target = self.folder / "new_samples"
        files = make_samples(target)
        self.assertEqual({file.parent for file in files}, {target})
        self.assertEqual(len(files), 2)
        with self.assertRaises(FileExistsError):
            make_samples(target)

    def test_model_answer_checks_sales_fact_and_sources(self):
        data = sales_metrics(ROOT / "data" / "sales_sample.xlsx")
        answer = "合成資料 2025 年 1 至 3 月產品 A 銷售額 405,000.00 元，來源列第 2、5、8 列。"
        self.assertIn("405000.00", verify_answer("sales", answer, data))
        with self.assertRaises(ValueError):
            verify_answer("sales", answer.replace("405,000.00", "405,100.00"), data)
        with self.assertRaises(ValueError):
            verify_answer("sales", answer.replace("1 至 3 月", "4 至 6 月"), data)

    def test_model_answer_checks_finance_period_and_source(self):
        data = finance_metrics(ROOT / "data" / "finance_sample.xlsx")
        answer = "合成財務資料 2025 年第三季資產負債率為 38.64%，資產及負債以萬元計，來源列第 4 列。"
        self.assertIn("38.64", verify_answer("finance", answer, data))
        with self.assertRaises(ValueError):
            verify_answer("finance", answer.replace("第 4 列", "第 3 列"), data)


if __name__ == "__main__":
    unittest.main()
