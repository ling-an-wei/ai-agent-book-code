"""不依賴外部模型的資料契約與客服路由驗收。"""

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from agents.coordinator.main import handle
from shared.database import connect, feedback_stats, init_db, save_feedback
from shared.services import (
    analyse_feedback, classify_feedback, recommend_products, route_request,
    search_knowledge, severity_from_rules,
)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.previous_db = os.environ.get("SUPPORT_DB")
        self.previous_model = os.environ.get("MODEL_MODE")
        os.environ["SUPPORT_DB"] = str(Path(self.folder.name) / "case.sqlite3")
        os.environ["MODEL_MODE"] = "off"
        init_db()

    def tearDown(self):
        if self.previous_db is None:
            os.environ.pop("SUPPORT_DB", None)
        else:
            os.environ["SUPPORT_DB"] = self.previous_db
        if self.previous_model is None:
            os.environ.pop("MODEL_MODE", None)
        else:
            os.environ["MODEL_MODE"] = self.previous_model
        self.folder.cleanup()

    def test_knowledge_source_and_no_answer(self):
        found = search_knowledge("如何重設密碼？")
        self.assertEqual(found["source_ids"], ["K01"])
        self.assertFalse(search_knowledge("如何申請海外發票？")["found"])
        self.assertFalse(search_knowledge("' OR 1=1 --")["found"])

    def test_recommendation_is_not_invented(self):
        self.assertEqual(recommend_products("推薦雲端儲存方案")["products"][0]["id"], "P01")
        self.assertFalse(recommend_products("推薦火星產品")["found"])

    def test_emotion_does_not_set_severity(self):
        self.assertEqual(severity_from_rules("我很失望")[0], "一般")
        self.assertEqual(severity_from_rules("我很滿意，但發現重複扣款"), ("緊急", True))
        result = asyncio.run(classify_feedback("我很失望"))
        self.assertEqual(result["source"], "規則")

    def test_idempotent_feedback_and_conflict(self):
        labels = asyncio.run(classify_feedback("重複扣款"))
        first, created = save_feedback("event-1", "重複扣款", labels)
        second, created_again = save_feedback("event-1", "重複扣款", labels)
        self.assertEqual(first, second)
        self.assertTrue(created)
        self.assertFalse(created_again)
        with self.assertRaises(ValueError):
            save_feedback("event-1", "另一筆內容", labels)
        with connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM feedback").fetchone()[0], 1)

    def test_empty_input_rejected(self):
        with self.assertRaises(ValueError):
            search_knowledge("  ")
        with self.assertRaises(ValueError):
            recommend_products("  ")

    def test_stats_are_counts_not_satisfaction(self):
        labels = asyncio.run(classify_feedback("服務有問題"))
        save_feedback("event-2", "服務有問題", labels)
        result = analyse_feedback("分析近7天的回饋")
        self.assertEqual(result["current_count"], 1)
        self.assertFalse(result["trend_available"])
        self.assertNotIn("satisfaction_score", result)
        with self.assertRaises(ValueError):
            feedback_stats(91)

    def test_route_priority_and_ambiguous_input(self):
        self.assertEqual(asyncio.run(route_request("分析近7天的回饋"))[0], "analysis")
        self.assertEqual(asyncio.run(route_request("我要投訴服務"))[0], "feedback")
        self.assertEqual(asyncio.run(route_request("推薦雲端儲存"))[0], "recommendation")
        self.assertEqual(asyncio.run(route_request("如何重設密碼？"))[0], "knowledge")
        self.assertIsNone(asyncio.run(route_request("你好"))[0])

    def test_downstream_failure_is_not_reported_as_success(self):
        with patch("agents.coordinator.main.send_a2a", new_callable=AsyncMock,
                   side_effect=httpx.ConnectError("service unavailable")):
            result = asyncio.run(handle("如何重設密碼？", "event-3"))
        self.assertEqual(result["status"], "unavailable")
        self.assertNotIn("data", result)


if __name__ == "__main__":
    unittest.main()
