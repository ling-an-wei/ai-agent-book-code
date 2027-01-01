# 第 5 章配套程式：產品與使用者研究

本章以十筆為案例編寫的虛構回饋和三項虛構產品，練習記錄、分組、期間比較、產品對照及待核查議題整理。資料不代表真實使用者、產品或市場。本程式沒有接入客服、問卷或社群平台；`channel` 是呼叫者提供的來源標記。MCP 服務公開工具，並不自行執行蒐集排程或預測留存率。

## 安裝與執行

使用 Python 3.12，在本目錄執行：

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python research_cli.py seed
.venv/bin/python research_cli.py summary 2026-11-01 2026-11-14
.venv/bin/python research_cli.py groups 2026-11-01 2026-11-14
.venv/bin/python research_cli.py respondent U01
.venv/bin/python research_cli.py periods 2026-11-01 2026-11-07 2026-11-08 2026-11-14
.venv/bin/python research_cli.py products P01 P02
.venv/bin/python research_cli.py candidates 2026-11-01 2026-11-14
.venv/bin/python verify_mcp.py
.venv/bin/python -m unittest discover -s tests -v
```

## 讓模型提出待核查假說

複製 `.env.example` 為 `.env`，填入支援 Chat Completions 與 JSON 輸出的模型服務設定。金鑰只留在本機；不要提交 `.env`。先執行上面的 `seed`，再執行：

```sh
.venv/bin/python research_cli.py brief 2026-11-01 2026-11-14
```

程式先按負面回饋門檻計數，取得候選回饋的短摘錄與 ID，再請模型提出待核查問題及核查步驟。回覆中的證據 ID 必須屬於本輪候選；引用通過只代表 ID 存在，不代表假說已被證實。模型請求失敗或引用無效時，程式停止，不會把假說寫入資料庫。只有合成回饋會送往模型服務。

`seed` 只在明確執行時建立 `research.sqlite3`。再次執行時不重複寫入相同樣本。若想重新開始，先備份並刪除自己產生的 `research.sqlite3`。CLI 可用 `--db` 指定另一個檔案，用 `--json` 檢視完整結構化結果。`record` 接收一份符合 `data/sample_feedback.json` 欄位格式的單筆 JSON 檔。

MCP 服務以 stdio 運作。Host 應使用本目錄 `.venv/bin/python` 的絕對路徑作為指令，以 `mcp_server.py` 的絕對路徑作為參數。先執行 `seed`，再連接服務。`verify_mcp.py` 會在暫存資料庫中啟動真正的 MCP Server，讀取七項工具、逐一呼叫並核對寫入後的筆數，不會修改本目錄的資料庫。

若要輸入真實資料，須先取得授權、定義保存期限與存取權限，並依實際目的重新檢查欄位。本章程式沒有登入與使用者隔離，僅供本機合成資料練習。`feedback_id` 用於去重；相同 ID 但內容不同會被拒絕。情緒標籤是輸入資料，不代表程式判定了使用者心理狀態。`candidates` 僅列出符合門檻的回饋主題，下一步須由人核對，不能當成預測結果。
