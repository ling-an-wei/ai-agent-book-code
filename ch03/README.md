# 第 3 章：辦公任務流程

本例以一筆虛構的任務資料示範：模型整理欄位、程式驗證並寫入、人工回報進度、產生提醒、查詢報表。資料保存在本機 SQLite；通知只匯出為 `.eml`，不會自動寄送。MCP 服務提供唯讀查詢，不負責排程或修改資料。

## 安裝

需要 Python 3.10 以上。於本資料夾執行：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

若要執行模型草稿，將 `.env.example` 複製為 `.env`，填入支援 OpenAI 相容對話介面的服務位址、金鑰和模型名稱。不要把 `.env` 提交到程式庫。其他命令不需要模型金鑰。

## 從合成資料開始

```sh
.venv/bin/python office.py init
.venv/bin/python office.py create-task --file sample-task.json --confirm
.venv/bin/python office.py list-tasks
.venv/bin/python office.py record-progress --task-id 1 --percent 40 --note 完成初步訪談 --event-key update-001 --on 2027-01-05 --confirm
.venv/bin/python office.py progress-history --task-id 1
.venv/bin/python office.py prepare-reminders --on 2027-01-05
.venv/bin/python office.py prepare-reminders --on 2027-01-05
.venv/bin/python office.py export-mails --out outbox --confirm
.venv/bin/python office.py report --on 2027-01-05
```

`--on` 固定示範日期，讓書中輸出可以重現。實際部署時應由外部排程器在適當時間執行提醒命令。`--confirm` 是本例寫入命令的明確確認旗標，並非身分驗證或權限系統。`event-key` 用來辨識重試的同一筆進度事件；新事件應使用新的鍵。

想從自然語言整理欄位時，可以執行：

```sh
.venv/bin/python office.py draft-task --text '替王小安建立競品調研任務，2027 年 1 月 4 日開始，1 月 18 日截止，臺北時區，預算 8000 元，每天提醒，收件者 xiaonan@example.invalid' --anchor 2027-01-04
```

草稿只會印出 JSON，**不會寫入資料庫**。先檢查欄位，再用 `create-task --file ... --confirm` 建立任務。正式系統須以實際使用者身份驗證及授權取代這個人工步驟。

## 週期與拒絕案例

下列命令使用獨立資料庫，避免與前面的每日案例混淆：

```sh
.venv/bin/python office.py --db weekly-demo.sqlite3 create-task --file sample-weekly.json --confirm
.venv/bin/python office.py --db weekly-demo.sqlite3 prepare-reminders --on 2027-01-05
.venv/bin/python office.py --db weekly-demo.sqlite3 prepare-reminders --on 2027-01-11
.venv/bin/python office.py --db weekly-demo.sqlite3 prepare-reminders --on 2027-01-11
.venv/bin/python office.py --db weekly-demo.sqlite3 complete-task --task-id 1 --confirm
.venv/bin/python office.py --db weekly-demo.sqlite3 prepare-reminders --on 2027-01-18
```

`sample-invalid.json` 故意缺少負責人。以下兩個命令預期回報錯誤並不寫入：

```sh
.venv/bin/python office.py --db guards-demo.sqlite3 create-task --file sample-task.json
.venv/bin/python office.py --db guards-demo.sqlite3 create-task --file sample-invalid.json --confirm
```

若重跑週期案例，請先使用新的資料庫檔名，否則舊任務和提醒仍會保留。

## MCP 唯讀工具

Host 的 MCP 設定以本機檔案的絕對路徑啟動 `.venv/bin/python mcp_server.py`，環境變數 `OFFICE_DB` 指向本資料夾的 `office.sqlite3`。工具有 `find_tasks`、`task_progress`、`reminders_due`、`progress_report`。設定格式因 Host 而異；服務走 stdio，標準輸出保留給協議訊息。可先執行：

```sh
.venv/bin/python verify_mcp.py
```

`verify_mcp.py` 自行建立暫存合成資料庫，逐一呼叫四項工具，不會改動工作目錄中的資料庫。此示範不實作網路認證與多使用者授權，僅適合本機合成資料。

## 驗證

```sh
.venv/bin/python -m unittest discover -s tests -v
```

測試使用暫存資料庫，涵蓋欄位驗證、進度重試、提醒去重、週期規則與未確認的寫入。若要重新跑示範，可刪除本例生成的 `office.sqlite3` 和 `outbox/` 後重建；請勿對自己的工作資料照做。
