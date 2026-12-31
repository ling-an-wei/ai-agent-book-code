import unittest
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from rag_core import DATA, KnowledgeSearch, build_index, read_json, retrieval_metrics, supported_by_evidence


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.model = __import__("rag_core").load_model()
        build_index(cls.model, output_dir=cls.folder)
        cls.search = KnowledgeSearch(cls.model, output_dir=cls.folder)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_query_and_independent_relation(self):
        query = "華東童裝第二季銷售額是多少？"
        self.assertEqual(self.search.vector_search(query, {"public", "sales"})[0]["id"], "K02")
        self.assertEqual(self.search.relation_search(query, {"public", "sales"})[0]["id"], "K02")
        rows = self.search.hybrid_search(query, {"public", "sales"})
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        self.assertIn("關係", next(r for r in rows if r["id"] == "K02")["routes"])

    def test_access_and_no_answer(self):
        self.assertTrue(all(r["id"] not in {"K01", "K02", "K04", "K05"} for r in self.search.hybrid_search("華東童裝第二季", {"public"})))
        query = "華東童裝第三季銷售額是多少？"
        self.assertFalse(supported_by_evidence(query, self.search.hybrid_search(query, {"public", "sales"})))

    def test_sales_requires_sales_access(self):
        result = subprocess.run(
            [sys.executable, "ch02.py", "sales", "--access", "public"],
            cwd=Path(__file__).resolve().parents[1],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.stdout.strip(), "無權讀取銷售資料。")

    def test_evaluation(self):
        records = read_json(Path(__file__).resolve().parents[1] / "data" / "evaluation.json")
        result = retrieval_metrics(records, lambda q: [r["id"] for r in self.search.vector_search(q, {"public", "sales"})])
        self.assertEqual(result["queries"], 8)
        self.assertGreaterEqual(result["recall_at_3"], 0.5)

    def test_index_staleness(self):
        altered = self.folder / "changed.json"
        altered.write_text(DATA.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "索引與文件"):
            KnowledgeSearch(self.model, data_path=altered, output_dir=self.folder)


if __name__ == "__main__":
    unittest.main()
