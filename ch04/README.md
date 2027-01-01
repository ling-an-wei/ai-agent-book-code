# 第 4 章配套程式：A2A 客服協作

本程式使用為教學案例編寫的虛構 FAQ、產品與回饋資料，在本機啟動五個獨立 HTTP 服務。客服協調器負責路由，其餘服務分別查找知識、篩選產品、記錄回饋及統計回饋。它們透過 A2A 1.0 的 JSON-RPC 介面交換訊息。範例僅綁定 127.0.0.1，沒有使用者身分驗證；請勿直接部署到公開網路，也不要匯入真實客戶資料。

## 安裝與驗收

需要 Python 3.10 或更新版本。在本目錄執行：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python start_all.py
```

保持啟動終端開啟，再於另一個終端執行：

```sh
.venv/bin/python test_client.py cards
.venv/bin/python test_client.py smoke
.venv/bin/python test_client.py ask '如何重設密碼？'
```

`cards` 讀取五份 Agent Card；`smoke` 實際送出 A2A 訊息，核對四條路由、FAQ 來源、無答案拒答及回饋重試。按 Ctrl+C 結束啟動程式，子行程也會退出。啟動失敗時查看 `logs/`。

## 可選的模型分類

不配置模型也能執行固定路由與規則分類。若要測試真實模型，複製 `.env.example` 為 `.env`，填寫所選模型服務的 `BASE_URL`、`API_KEY` 與 `MODEL_NAME`。服務須接受 OpenAI 相容的 Chat Completions 請求。請只用合成文字測試；`.env` 不屬於發行內容。

```sh
.venv/bin/python test_client.py model-check
```

模型只標註情緒與主題，程式會檢查回傳的 JSON 與列舉值。緊急程度由明確規則判斷；模型失敗時回傳值會標明使用規則。若只想執行離線測試，在 `.env` 設定 `MODEL_MODE=off`。

## 資料邊界

`support.sqlite3` 是本機合成案例資料。四個下游服務共用它，這不構成跨組織資料隔離。知識查找只做 FAQ 字詞比對，並回傳來源 ID，不等於第 2 章的完整 RAG。產品篩選按字詞命中數排序，沒有使用個人資料。回饋記錄以 A2A 訊息 ID 防止同一請求重試時重複寫入；不同請求即使文字相同仍可能新增。回饋統計只給數量，不把少量樣本換算成滿意度。

正式環境需要獨立處理身分驗證、授權、網路傳輸、資料保留、稽核、服務就緒、模型輸入脫敏及人工覆核。本章的 Agent Card 只描述能力與介面，不能取代這些控制。
