# 第 7 章：預算與產銷決策草案

本章的預算與銷售輸入表格是為演示編製的虛構業務資料；程式提供本機唯讀分析示例。所有建議額和生產量都須由人確認；程式不修改企業資料、不核准預算、不下單。

## 環境與執行

需要 Python 3.10 以上。從本目錄執行：

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python analysis_cli.py zero --brief
python analysis_cli.py incremental --brief
python analysis_cli.py execution --brief
python analysis_cli.py forecast --brief
python analysis_cli.py production --brief
python -m unittest -q test_decision.py
python verify_mcp.py
python model_host.py proposal --env .env
python model_host.py execution --env .env
```

Windows 可改用 `.venv\Scripts\activate`。去掉 `--brief` 可查看含來源列、雜湊與限制的完整 JSON。`verify_mcp.py` 會啟動本機 stdio Server 並實際呼叫四項工具，無需模型 API 金鑰。模型問答需先把 `.env.example` 複製成 `.env`，填入 `BASE_URL`、`API_KEY`、`MODEL_NAME`；模型服務需支援 OpenAI 相容的 Chat Completions 工具呼叫。密鑰留在本機，勿提交或打包 `.env`。若要在自己的 Host 使用，設定 `mcp_server.py` 為本機 stdio 啟動命令，並自行評估資料授權。

## 資料口徑

| 檔案 | 內容 | 重要邊界 |
| --- | --- | --- |
| `budget_zero_based.xlsx` | 2026 年上限、保留額與三筆申請 | 輸出為按優先序計算的建議額，不是核准額或全域最優配置 |
| `budget_incremental.xlsx` | 2025 年實際額與 2026 年申請額 | 比較基準是前一年實際額，不是前一年預算額 |
| `budget_execution.xlsx` | 截至 2025-10-31 的核准額與實際額 | 空白實際額不是零；整體執行率顯示不適用 |
| `sales_history.xlsx` | 產品 A 的 24 個連續月度銷量 | 兩個簡單基線以三步滾動回測選擇；不聲稱統計信賴度 |
| `production_config.json` | 庫存、產能、成本及 2026-02 情境係數 | 情境係數是明示假設，材料費與等效人力只是估計 |

工作簿均為本書自行構造的資料，不代表任何真實企業或市場。修改樣本時先複製到別的目錄，再以 `--data 目錄` 執行。`make_samples.py --output 新目錄` 可重新生成相同數值的檔案，拒絕覆蓋已存在檔案。每次建立的 XLSX 封裝時間可能不同，因此 SHA-256 用於辨認具體檔案版本，不是預先固定的測試常數。

## 模組

- `decision.py`：資料契約、預算計算、預測回測及產銷草案。
- `analysis_cli.py`：人工核對摘要與完整 JSON。
- `mcp_server.py`：四項唯讀 MCP 工具；沒有 Agent 的規劃或自主行動。
- `verify_mcp.py`：實測 stdio 工具清單與呼叫結果。
- `model_host.py`：以真實模型 API 選擇 MCP 工具、取得結果並核對回答的金額與狀態；不執行審批。
- `test_decision.py`：數值口徑、缺值、公式、時間順序、庫存平衡與模型回答邊界測試。

正式接入須另行處理授權、資料版本、幣別、預算規則、交期、良率、批量、採購及審批流程。不要把本例輸出直接作為真實經營決策。
