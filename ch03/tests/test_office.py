import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from office import (create_task, record_progress, prepare_reminders, pending_reminders,
                    export_messages, complete_task, due_tasks, report, list_tasks, progress_history)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "sample-task.json").read_text(encoding="utf-8"))


class OfficeFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "office.sqlite3"

    def test_create_progress_remind_export_and_complete(self):
        task_id = create_task(self.db, SAMPLE)
        self.assertEqual(task_id, 1)
        pid = record_progress(self.db, task_id, 40, "完成訪談", "evt-01", "2027-01-05")
        self.assertEqual(record_progress(self.db, task_id, 40, "完成訪談", "evt-01", "2027-01-05"), pid)
        with self.assertRaises(ValueError):
            record_progress(self.db, task_id, 40, "完成訪談", "evt-01", "2027-01-06")
        self.assertEqual(progress_history(self.db, task_id)[0]["percent"], 40)
        self.assertEqual(prepare_reminders(self.db, "2027-01-05"), (1, 1))
        self.assertEqual(prepare_reminders(self.db, "2027-01-05"), (1, 0))
        self.assertEqual(len(pending_reminders(self.db)), 1)
        out = Path(self.tmp.name) / "outbox"
        self.assertEqual(export_messages(self.db, out), 1)
        self.assertEqual(export_messages(self.db, out), 0)
        self.assertIn("xiaonan@example.invalid", next(out.glob("*.eml")).read_text())
        complete_task(self.db, task_id)
        self.assertEqual(due_tasks(self.db, "2027-01-06"), [])
        self.assertIn("未完成逾期：0", report(self.db, "2027-01-20"))

    def test_invalid_fields_do_not_write(self):
        for change in ({"due_date": "2027-01-01"}, {"budget": -1},
                       {"timezone": "Not/AZone"}, {"recipient": "bad"},
                       {"frequency": ["daily"]}):
            fields = {**SAMPLE, **change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                create_task(self.db, fields)
        self.assertEqual(list_tasks(self.db), [])

    def test_progress_requires_id_and_valid_percent(self):
        task_id = create_task(self.db, SAMPLE)
        with self.assertRaises(ValueError):
            record_progress(self.db, task_id + 1, 50, "錯誤任務", "evt-01")
        with self.assertRaises(ValueError):
            record_progress(self.db, task_id, 120, "超出範圍", "evt-02")
        self.assertEqual(progress_history(self.db, task_id), [])

    def test_weekly_anchor_and_exact_owner_query(self):
        fields = {**SAMPLE, "frequency": "weekly"}
        create_task(self.db, fields)
        self.assertEqual(due_tasks(self.db, "2027-01-05"), [])
        self.assertEqual(len(due_tasks(self.db, "2027-01-11")), 1)
        self.assertEqual(list_tasks(self.db, "王小安' OR 1=1 --"), [])

    def test_cli_rejects_unconfirmed_write(self):
        result = subprocess.run([sys.executable, str(ROOT / "office.py"), "--db", str(self.db),
                                 "create-task", "--file", str(ROOT / "sample-task.json")],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(self.db.exists())


if __name__ == "__main__":
    unittest.main()
