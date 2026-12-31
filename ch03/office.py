"""可核對的辦公任務流程：模型只提出草稿，寫入由明確指令確認。"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import date, datetime, timezone
from email.message import EmailMessage
import json
import os
from pathlib import Path
import re
import sqlite3
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

BASE = Path(__file__).resolve().parent
EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
FREQUENCIES = {"none", "daily", "weekly"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def database(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(path: Path) -> None:
    with database(path) as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            owner TEXT NOT NULL,
            start_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            timezone TEXT NOT NULL,
            budget INTEGER NOT NULL CHECK (budget >= 0),
            frequency TEXT NOT NULL CHECK (frequency IN ('none','daily','weekly')),
            recipient TEXT,
            status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','done')),
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS progress (
            id INTEGER PRIMARY KEY,
            task_id INTEGER NOT NULL REFERENCES tasks(id),
            percent INTEGER NOT NULL CHECK (percent BETWEEN 0 AND 100),
            note TEXT NOT NULL,
            event_key TEXT NOT NULL UNIQUE,
            recorded_on TEXT NOT NULL,
            logged_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY,
            task_id INTEGER NOT NULL REFERENCES tasks(id),
            on_date TEXT NOT NULL,
            recipient TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','exported')),
            created_at TEXT NOT NULL,
            exported_at TEXT,
            UNIQUE(task_id, on_date, recipient)
        );
        """)


def iso_date(value: str, field: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"{field} 須為 YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} 不是有效日期") from exc


def checked_task(fields: dict) -> dict:
    if not isinstance(fields, dict):
        raise ValueError("任務草稿必須是 JSON 物件")
    title = fields.get("title")
    owner = fields.get("owner")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("缺少任務名稱 title")
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError("缺少負責人 owner")
    start = iso_date(fields.get("start_date"), "start_date")
    due = iso_date(fields.get("due_date"), "due_date")
    if due < start:
        raise ValueError("截止日期不得早於開始日期")
    tz = fields.get("timezone")
    if not isinstance(tz, str) or not tz:
        raise ValueError("缺少 IANA 時區 timezone")
    try:
        ZoneInfo(tz)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("timezone 不是可用的 IANA 時區") from exc
    budget = fields.get("budget", 0)
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
        raise ValueError("budget 須為非負整數")
    frequency = fields.get("frequency", "none")
    if not isinstance(frequency, str) or frequency not in FREQUENCIES:
        raise ValueError("frequency 只能是 none、daily 或 weekly")
    recipient = fields.get("recipient")
    if recipient is not None and (not isinstance(recipient, str) or not EMAIL.fullmatch(recipient)):
        raise ValueError("recipient 不是有效的郵件地址")
    if frequency != "none" and not recipient:
        raise ValueError("啟用提醒時須提供 recipient")
    return dict(title=title.strip(), owner=owner.strip(), start_date=start.isoformat(),
                due_date=due.isoformat(), timezone=tz, budget=budget,
                frequency=frequency, recipient=recipient)


def create_task(path: Path, fields: dict) -> int:
    data = checked_task(fields)
    init_db(path)
    with database(path) as conn:
        cur = conn.execute("""
            INSERT INTO tasks(title,owner,start_date,due_date,timezone,budget,frequency,recipient,created_at)
            VALUES (:title,:owner,:start_date,:due_date,:timezone,:budget,:frequency,:recipient,:created_at)
        """, {**data, "created_at": utc_now()})
        return int(cur.lastrowid)


def list_tasks(path: Path, owner: str | None = None) -> list[dict]:
    init_db(path)
    with database(path) as conn:
        if owner:
            rows = conn.execute("SELECT * FROM tasks WHERE owner = ? ORDER BY id", (owner,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()
        return [dict(row) for row in rows]


def get_task(conn: sqlite3.Connection, task_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise ValueError(f"找不到任務 #{task_id}")
    return row


def record_progress(path: Path, task_id: int, percent: int, note: str, event_key: str,
                    on_date: str | None = None) -> int:
    if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 100:
        raise ValueError("進度百分比須介於 0 至 100")
    if (not isinstance(note, str) or not note.strip()
            or not isinstance(event_key, str) or not event_key.strip()):
        raise ValueError("進度說明與事件識別碼不可空白")
    init_db(path)
    with database(path) as conn:
        task = get_task(conn, task_id)
        if task["status"] == "done":
            raise ValueError("已完成任務不可再新增進度")
        day = (iso_date(on_date, "on_date") if on_date else
               datetime.now(ZoneInfo(task["timezone"])).date())
        if day < iso_date(task["start_date"], "start_date"):
            raise ValueError("進度日期不得早於任務開始日期")
        old = conn.execute(
            "SELECT id,task_id,percent,note,recorded_on "
            "FROM progress WHERE event_key = ?", (event_key,)
        ).fetchone()
        if old:
            same = (old["task_id"] == task_id
                    and old["percent"] == percent
                    and old["note"] == note
                    and old["recorded_on"] == day.isoformat())
            if not same:
                raise ValueError("事件識別碼已用於其他進度")
            return int(old["id"])
        cur = conn.execute("""
            INSERT INTO progress(task_id,percent,note,event_key,recorded_on,logged_at)
            VALUES (?,?,?,?,?,?)
        """, (task_id, percent, note, event_key, day.isoformat(), utc_now()))
        return int(cur.lastrowid)


def complete_task(path: Path, task_id: int) -> None:
    init_db(path)
    with database(path) as conn:
        get_task(conn, task_id)
        conn.execute("UPDATE tasks SET status = 'done' WHERE id = ?", (task_id,))


def progress_history(path: Path, task_id: int) -> list[dict]:
    init_db(path)
    with database(path) as conn:
        get_task(conn, task_id)
        rows = conn.execute("SELECT percent,note,recorded_on FROM progress WHERE task_id=? ORDER BY id",
                            (task_id,)).fetchall()
        return [dict(row) for row in rows]


def due_tasks(path: Path, on_date: str) -> list[dict]:
    day = iso_date(on_date, "on_date")
    result = []
    for task in list_tasks(path):
        if task["status"] != "open" or task["frequency"] == "none":
            continue
        start = iso_date(task["start_date"], "start_date")
        due = iso_date(task["due_date"], "due_date")
        if not start <= day <= due:
            continue
        if task["frequency"] == "weekly" and (day - start).days % 7 != 0:
            continue
        result.append(task)
    return result


def prepare_reminders(path: Path, on_date: str) -> tuple[int, int]:
    due = due_tasks(path, on_date)
    inserted = 0
    with database(path) as conn:
        for task in due:
            cur = conn.execute("""
                INSERT OR IGNORE INTO reminders(task_id,on_date,recipient,created_at)
                VALUES (?,?,?,?)
            """, (task["id"], on_date, task["recipient"], utc_now()))
            inserted += cur.rowcount
    return len(due), inserted


def pending_reminders(path: Path) -> list[dict]:
    init_db(path)
    with database(path) as conn:
        rows = conn.execute("""
            SELECT r.id,r.task_id,r.on_date,r.recipient,t.title,t.owner,t.due_date
            FROM reminders r JOIN tasks t ON t.id=r.task_id
            WHERE r.status='pending' ORDER BY r.id
        """).fetchall()
        return [dict(row) for row in rows]


def export_messages(path: Path, out_dir: Path) -> int:
    """只輸出本機 .eml，不連接郵件伺服器。"""
    messages = pending_reminders(path)
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for item in messages:
        msg = EmailMessage()
        msg["From"] = "任務提醒 <noreply@example.invalid>"
        msg["To"] = item["recipient"]
        msg["Subject"] = f"任務提醒：{item['title']}"
        msg.set_content(f"任務 #{item['task_id']}：{item['title']}\n負責人：{item['owner']}\n截止日期：{item['due_date']}\n")
        dest = out_dir / f"reminder-{item['id']}.eml"
        if not dest.exists():
            with dest.open("xb") as handle:
                handle.write(msg.as_bytes())
        with database(path) as conn:
            conn.execute("UPDATE reminders SET status='exported',exported_at=? WHERE id=? AND status='pending'",
                         (utc_now(), item["id"]))
        count += 1
    return count


def report(path: Path, on_date: str) -> str:
    today = iso_date(on_date, "on_date")
    tasks = list_tasks(path)
    with database(path) as conn:
        rows = conn.execute("""
            SELECT p.task_id,p.percent,p.note FROM progress p
            JOIN (SELECT task_id, MAX(id) AS id FROM progress
                  WHERE recorded_on <= ? GROUP BY task_id) last ON last.id=p.id
        """, (on_date,)).fetchall()
    latest = {row["task_id"]: row for row in rows}
    overdue = sum(task["status"] == "open" and iso_date(task["due_date"], "due_date") < today
                  for task in tasks)
    lines = [f"任務進度摘要（{on_date}）", f"任務數：{len(tasks)}；未完成逾期：{overdue}"]
    for task in tasks:
        row = latest.get(task["id"])
        percent = f"{row['percent']}%" if row else "尚無進度"
        flag = "，逾期" if task["status"] == "open" and iso_date(task["due_date"], "due_date") < today else ""
        lines.append(f"#{task['id']} {task['title']}｜{task['owner']}｜{task['status']}｜{percent}{flag}")
    lines.append("說明：完成比例是人工回報，並非掙值指標。")
    return "\n".join(lines)


def load_env(path: Path) -> dict[str, str]:
    values = dict(os.environ)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    return values


def model_draft(kind: str, instruction: str, anchor: str, env_path: Path) -> dict:
    iso_date(anchor, "anchor")
    if kind not in {"task", "progress"}:
        raise ValueError("不支援的草稿類型")
    config = load_env(env_path)
    base, key, model = (config.get(name, "") for name in ("BASE_URL", "API_KEY", "MODEL_NAME"))
    if not all((base, key, model)):
        raise ValueError("請先在 .env 設定 BASE_URL、API_KEY、MODEL_NAME")
    schema = ("title, owner, start_date, due_date, timezone, budget, frequency, recipient" if kind == "task"
              else "task_id, percent, note")
    prompt = ("請只回傳 JSON 物件，不要 Markdown。未提供的欄位填 null，禁止猜測。"
              f"欄位：{schema}。日期格式為 YYYY-MM-DD；預算為整數；"
              "frequency 只能填 none、daily、weekly；時區須為 IANA 名稱。"
              f"今天是 {anchor}。"
              f"使用者文字：{instruction}")
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
               "temperature": 0, "max_tokens": 900,
               "response_format": {"type": "json_object"}}
    url = base.rstrip("/") + "/chat/completions"
    for _ in range(2):
        try:
            response = httpx.post(url, json=payload,
                                  headers={"Authorization": f"Bearer {key}"}, timeout=35)
            response.raise_for_status()
            body = response.json()
            choice = body["choices"][0]
            content = (choice["message"]["content"] or "").strip()
            if choice.get("finish_reason") == "length" or not content:
                continue
            draft = json.loads(content)
            if isinstance(draft, dict):
                return draft
        except (KeyError, IndexError, json.JSONDecodeError, TypeError, AttributeError):
            continue
    raise ValueError("模型未返回可解析的 JSON 草稿，資料未寫入")


def main() -> None:
    parser = argparse.ArgumentParser(description="辦公任務的可核對流程")
    parser.add_argument("--db", type=Path, default=BASE / "office.sqlite3")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    draft = sub.add_parser("draft-task")
    draft.add_argument("--text", required=True)
    draft.add_argument("--anchor", required=True)
    draft.add_argument("--env", type=Path, default=BASE / ".env")
    progress_draft = sub.add_parser("draft-progress")
    progress_draft.add_argument("--text", required=True)
    progress_draft.add_argument("--task-id", type=int, required=True)
    progress_draft.add_argument("--anchor", required=True)
    progress_draft.add_argument("--env", type=Path, default=BASE / ".env")
    create = sub.add_parser("create-task")
    create.add_argument("--file", type=Path, required=True)
    create.add_argument("--confirm", action="store_true")
    listing = sub.add_parser("list-tasks")
    listing.add_argument("--owner")
    prog = sub.add_parser("record-progress")
    prog.add_argument("--task-id", type=int, required=True)
    prog.add_argument("--percent", type=int, required=True)
    prog.add_argument("--note", required=True)
    prog.add_argument("--event-key", required=True)
    prog.add_argument("--on", help="重現案例時指定 YYYY-MM-DD；省略則使用任務時區的今天")
    prog.add_argument("--confirm", action="store_true")
    hist = sub.add_parser("progress-history")
    hist.add_argument("--task-id", type=int, required=True)
    done = sub.add_parser("complete-task")
    done.add_argument("--task-id", type=int, required=True)
    done.add_argument("--confirm", action="store_true")
    remind = sub.add_parser("prepare-reminders")
    remind.add_argument("--on", required=True)
    export = sub.add_parser("export-mails")
    export.add_argument("--out", type=Path, required=True)
    export.add_argument("--confirm", action="store_true")
    summary = sub.add_parser("report")
    summary.add_argument("--on", required=True)
    args = parser.parse_args()
    try:
        if args.command == "init":
            init_db(args.db)
            print(f"資料庫已建立：{args.db.name}")
        elif args.command == "draft-task":
            draft_data = model_draft("task", args.text, args.anchor, args.env)
            print(json.dumps(draft_data, ensure_ascii=False, indent=2))
        elif args.command == "draft-progress":
            instruction = f"任務 ID 為 {args.task_id}。{args.text}"
            draft_data = model_draft("progress", instruction, args.anchor, args.env)
            if draft_data.get("task_id") != args.task_id:
                raise ValueError("模型草稿的任務 ID 與指定 ID 不同，資料未寫入")
            percent = draft_data.get("percent")
            if isinstance(percent, bool) or not isinstance(percent, int) or not 0 <= percent <= 100:
                raise ValueError("模型草稿的進度百分比無效，資料未寫入")
            if not isinstance(draft_data.get("note"), str) or not draft_data["note"].strip():
                raise ValueError("模型草稿缺少進度說明，資料未寫入")
            print(json.dumps(draft_data, ensure_ascii=False, indent=2))
        elif args.command == "create-task":
            if not args.confirm:
                raise ValueError("請先核對草稿，再加上 --confirm 寫入")
            fields = json.loads(args.file.read_text(encoding="utf-8"))
            task_id = create_task(args.db, fields)
            print(f"任務 #{task_id} 已建立：{fields['title']}")
        elif args.command == "list-tasks":
            for task in list_tasks(args.db, args.owner):
                print(f"#{task['id']} {task['title']}｜{task['owner']}｜{task['status']}｜截止 {task['due_date']}")
        elif args.command == "record-progress":
            if not args.confirm:
                raise ValueError("請核對任務 ID 與進度，再加上 --confirm 寫入")
            pid = record_progress(args.db, args.task_id, args.percent, args.note, args.event_key,
                                  args.on)
            print(f"進度 #{pid} 已記錄：任務 #{args.task_id}，{args.percent}%")
        elif args.command == "progress-history":
            for row in progress_history(args.db, args.task_id):
                print(f"{row['recorded_on']}｜{row['percent']}%｜{row['note']}")
        elif args.command == "complete-task":
            if not args.confirm:
                raise ValueError("請核對任務 ID，再加上 --confirm 完成")
            complete_task(args.db, args.task_id)
            print(f"任務 #{args.task_id} 已標記完成")
        elif args.command == "prepare-reminders":
            due, added = prepare_reminders(args.db, args.on)
            print(f"應提醒任務：{due}；新增待發通知：{added}")
        elif args.command == "export-mails":
            if not args.confirm:
                raise ValueError("請先核對收件人，再加上 --confirm 匯出")
            count = export_messages(args.db, args.out)
            print(f"已匯出 {count} 封 .eml 至 {args.out}；沒有發送郵件")
        elif args.command == "report":
            print(report(args.db, args.on))
    except (ValueError, OSError, sqlite3.Error, httpx.HTTPError) as exc:
        parser.exit(2, f"錯誤：{exc}\n")


if __name__ == "__main__":
    main()
