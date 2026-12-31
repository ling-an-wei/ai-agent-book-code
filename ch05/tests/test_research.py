"""資料契約、期間、去重及空資料的回歸檢查。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model_brief import model_brief, validate_hypotheses
from research import (compare_periods, compare_products, feedback_summary,
                      init_db, record_feedback, respondent_summary,
                      review_candidates, seed, topic_groups)


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "research.sqlite3"
        self.assertEqual(seed(self.db), 10)

    def test_seed_idempotent(self):
        self.assertEqual(seed(self.db), 0)
        self.assertEqual(feedback_summary(self.db, "2026-11-01", "2026-11-14")["feedback_count"], 10)

    def test_record_idempotent_and_conflict(self):
        item = json.loads((Path(__file__).resolve().parents[1] / "data" / "sample_feedback.json").read_text())[0]
        self.assertEqual(record_feedback(self.db, item)["status"], "已存在，未重複寫入")
        with self.assertRaises(ValueError):
            record_feedback(self.db, {**item, "note": "被改寫的回饋"})

    def test_invalid_fields_and_date(self):
        with self.assertRaises(ValueError):
            record_feedback(self.db, ["不是單筆物件"])
        item = {"feedback_id": "F11", "respondent_id": "U11", "channel": "社群",
                "submitted_on": "2026-11-14", "topic": "搜尋", "sentiment": "負面", "note": "測試"}
        with self.assertRaises(ValueError):
            record_feedback(self.db, item)
        with self.assertRaises(ValueError):
            record_feedback(self.db, {**item, "channel": "問卷", "submitted_on": "2026-02-30"})
        with self.assertRaises(ValueError):
            record_feedback(self.db, {**item, "channel": ["問卷"]})
        with self.assertRaises(ValueError):
            record_feedback(self.db, {**item, "channel": "問卷", "feedback_id": "  "})

    def test_period_counts_and_equal_duration(self):
        result = compare_periods(self.db, "2026-11-01", "2026-11-07", "2026-11-08", "2026-11-14")
        self.assertEqual((result["first"]["feedback_count"], result["second"]["feedback_count"]), (4, 6))
        self.assertEqual(result["count_difference"], 2)
        self.assertEqual(feedback_summary(self.db, "2026-11-01", "2026-11-01")["feedback_count"], 1)
        self.assertEqual(feedback_summary(self.db, "2026-11-13", "2026-11-13")["feedback_count"], 1)
        with self.assertRaises(ValueError):
            compare_periods(self.db, "2026-11-01", "2026-11-06", "2026-11-08", "2026-11-14")

    def test_groups_are_not_profiles(self):
        groups = topic_groups(self.db, "2026-11-01", "2026-11-14")
        search = next(item for item in groups if item["topic"] == "搜尋")
        self.assertEqual(search["feedback_count"], 5)
        self.assertEqual(search["respondent_count"], 4)
        self.assertEqual(search["negative_count"], 4)
        self.assertEqual(respondent_summary(self.db, "U01")["feedback_count"], 2)

    def test_catalog_source_and_unknown(self):
        result = compare_products(["P01", "P02"])
        self.assertEqual(result["source"], "合成產品型錄 v1")
        with self.assertRaises(ValueError):
            compare_products(["P01", "P99"])
        with self.assertRaises(ValueError):
            compare_products(["P01", ["P02"]])

    def test_candidates_and_empty_period(self):
        rows = review_candidates(self.db, "2026-11-01", "2026-11-14", 2)
        self.assertEqual([row["topic"] for row in rows], ["搜尋"])
        self.assertEqual(rows[0]["negative_feedback_count"], 4)
        self.assertEqual(rows[0]["evidence_ids"], ["F01", "F02", "F05", "F09"])
        self.assertEqual(review_candidates(self.db, "2026-11-01", "2026-11-14", 5), [])
        self.assertEqual(review_candidates(self.db, "2026-12-01", "2026-12-07"), [])
        self.assertEqual(feedback_summary(self.db, "2026-12-01", "2026-12-07")["feedback_count"], 0)

    def test_uninitialized_db_rejected(self):
        other = Path(self.temp.name) / "missing.sqlite3"
        with self.assertRaises(ValueError):
            feedback_summary(other, "2026-11-01", "2026-11-14")

    def test_model_brief_rejects_unknown_evidence(self):
        result = {"hypotheses": [{"question": "篩選是否漏找文件？",
                                   "evidence_ids": ["F99"],
                                   "verification_step": "固定查詢並重現"}]}
        with self.assertRaisesRegex(ValueError, "候選以外"):
            validate_hypotheses(result, {"F01", "F05"})

    def test_model_brief_skips_model_when_no_candidate(self):
        result = model_brief(self.db, "2026-11-01", "2026-11-14", 5,
                             Path(self.temp.name) / "absent.env")
        self.assertEqual(result, {"candidates": [], "hypotheses": []})


if __name__ == "__main__":
    unittest.main()
