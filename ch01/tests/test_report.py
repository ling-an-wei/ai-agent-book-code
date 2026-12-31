import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("report", ROOT / "analyze_report.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


class ReportTests(unittest.TestCase):
    def test_sales_format(self):
        self.assertEqual(report.read_sales(ROOT / "examples/sales.txt"), [100, 120, 130, 90, 80])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sales.txt"
            for value in ("", "2月: 100\n", "1月: 100\n1月: 120\n", "1月: 無資料\n"):
                path.write_text(value, encoding="utf-8")
                with self.assertRaises(ValueError):
                    report.read_sales(path)

    def test_html_escapes_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            image = folder / "chart.png"
            image.write_bytes(b"test-image")
            output = folder / "report.html"
            report.write_html_report([10, 20], image, output, "<script>alert(1)</script>")
            text = output.read_text(encoding="utf-8")
            self.assertIn("銷售總量 30", text)
            self.assertIn("&lt;script&gt;", text)
            self.assertNotIn("<script>", text)
