"""核對樣本數值、循環、失敗覆蓋和不覆寫行為。"""

import json
import tempfile
import unittest
from pathlib import Path

from analysis import SAMPLE, analyze
from examples.sample_project.store.orders import create_order
from shared.code_parser import scan_project
from shared.report_generator import save_draft
from model_host import verify_answer


class CodeAnalysisTests(unittest.TestCase):
    def test_sample_business_rules_run(self):
        self.assertEqual(create_order("u01", "p01", 1)["狀態"], "草案")
        self.assertEqual(create_order("u01", "p01", 0)["原因"], "數量須大於零")
        self.assertEqual(create_order("u02", "p01", 1)["原因"], "使用者未啟用")

    def test_sample_edges_and_call_ambiguity(self):
        result = analyze()
        self.assertEqual(result["狀態"], "完整")
        self.assertEqual(result["掃描"]["成功解析檔案數"], 6)
        edges = {(item["來源"], item["目標"]) for item in result["依賴"]["依賴邊"]}
        self.assertIn(("store.orders", "store.users"), edges)
        self.assertIn(("store.orders", "store.catalog"), edges)
        self.assertEqual(len(result["呼叫查詢_get_user"]["可對應呼叫位置"]), 1)
        self.assertEqual(len(result["呼叫查詢_get_user"]["同名但未能對應"]), 1)
        self.assertEqual(result["依賴"]["潛在受影響模組"]["store.users"],
                         ["store.api", "store.orders", "store.reports"])

    def test_review_signals_and_async_candidate(self):
        result = analyze()
        signals = result["維護提示"]["提示"]
        self.assertTrue(any(item["訊號"] == "圈複雜度" and item["數值"] == 5 for item in signals))
        self.assertTrue(any(item["訊號"] == "函式實體跨度" and item["數值"] == 12 for item in signals))
        self.assertTrue(any(item["函式"] == "preview_order" and item["非同步"]
                            for item in result["介面候選"]))

    def test_cycle_and_parse_failure_are_visible(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.py").write_text("import b\n", encoding="utf-8")
            (root / "b.py").write_text("import a\n", encoding="utf-8")
            (root / "broken.py").write_text("def bad(:\n", encoding="utf-8")
            result = analyze(root)
            self.assertEqual(result["狀態"], "部分結果：有檔案未能解析")
            self.assertEqual(result["掃描"]["符合範圍的檔案數"], 3)
            self.assertEqual(result["掃描"]["成功解析檔案數"], 2)
            self.assertEqual(result["依賴"]["循環群組"], [["a", "b"]])
            self.assertEqual(result["掃描"]["失敗"][0]["檔案"], "broken.py")

    def test_excluded_dirs_and_symlink(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "main.py").write_text("pass\n", encoding="utf-8")
            (root / "build").mkdir()
            (root / "build" / "wrong.py").write_text("def bad(:\n", encoding="utf-8")
            (root / "link.py").symlink_to(root / "main.py")
            result = scan_project(root)
            self.assertEqual(result.eligible_files, 1)
            self.assertIn("build/", result.ignored)
            self.assertIn("link.py", result.ignored)

    def test_draft_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "architecture.md"
            report = analyze(SAMPLE)
            save_draft(report, target)
            before = target.read_bytes()
            with self.assertRaises(FileExistsError):
                save_draft(report, target)
            self.assertEqual(target.read_bytes(), before)

    def test_model_impact_rejects_extra_module(self):
        report = analyze()
        data = {"狀態": report["狀態"], "失敗": report["掃描"]["失敗"], "結果": report["依賴"]}
        good = {"modules": ["store.api", "store.orders", "store.reports"],
                "basis": "static_import", "proves_failure": False}
        verify_answer("impact", json.dumps(good), data)
        with self.assertRaises(ValueError):
            verify_answer("impact", json.dumps({**good, "modules": good["modules"] + ["store.catalog"]}), data)

    def test_model_calls_preserves_ambiguity(self):
        report = analyze()
        data = {"狀態": report["狀態"], "失敗": report["掃描"]["失敗"],
                "結果": report["呼叫查詢_get_user"]}
        good = {"confirmed_count": 1, "ambiguous_count": 1,
                "confirmed_name": "lookup_user", "ambiguous_name": "repository.get_user",
                "ambiguity_resolved": False}
        verify_answer("calls", json.dumps(good), data)
        with self.assertRaises(ValueError):
            verify_answer("calls", json.dumps({**good, "ambiguity_resolved": True}), data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
