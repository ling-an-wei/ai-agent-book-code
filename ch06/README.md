# 第 6 章配套程式：從 Excel 到可核查的分析結果

本章提供兩份以虛構業務數值編製的 Excel 範例工作簿。銷售與財務工作簿是獨立案例，金額分別以「元」與「萬元」作示例單位，均未指定幣別，也不代表真實企業。程式先驗證表頭、日期、數值與缺值，再計算指標；報告保留輸入檔的 SHA-256 與來源列。MCP Server 只公開三項唯讀工具，沒有自動排程或自主決策。

## 安裝

使用 Python 3.12，在 `ch06` 目錄執行：

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 逐步執行

```sh
.venv/bin/python analysis_cli.py sales
.venv/bin/python analysis_cli.py finance
.venv/bin/python analysis_cli.py definition M04
.venv/bin/python verify_mcp.py
.venv/bin/python -m unittest -q test_analysis.py
```

## 讓模型選擇 MCP 工具並回答

將 `.env.example` 複製為 `.env`，填入支援 Chat Completions 與工具呼叫的模型服務設定。金鑰只保存在本機，不要放入配套發行包。先用合成工作簿執行：

```sh
.venv/bin/python model_host.py sales
.venv/bin/python model_host.py finance
```

`model_host.py` 先讓模型從三項 MCP 工具中選擇，再由本機 Host 實際呼叫工具，把結果交還模型組織回答。程式核對回答的關鍵數值、期間與單位；若模型沒有選到預期工具，或回答未通過核對，命令會報錯。這是兩道真實模型請求及一次真實 MCP 呼叫，不會把固定測試文字冒充模型結果。示例工作簿是合成資料，正式使用仍須驗證更多事實句及資料授權。

`sales` 會產生 `metrics.json`、`report.txt` 與無外部 JavaScript 的 `sales_chart.svg`；`finance` 產生指標與文字報告。檔案位於新的 `output/<類型>-<執行編號>/`，重跑不會覆蓋上一批結果。可用 `--input` 指定另一份符合相同表頭的 `.xlsx`，用 `--output` 指定輸出目錄。`make_samples.py --output <新目錄>` 可以重新產生合成工作簿；若目標檔案已存在，程式會拒絕覆蓋。

`sales`、`finance` 與 `verify_mcp.py` 只在本機處理工作簿。執行 `model_host.py` 時，Host 會把使用者問題及工具結果送到設定的模型服務，原始工作簿檔案留在本機。真實資料接入前，仍須按用途處理授權、檔案存取、幣別、退貨與稅額口徑，以及資料保留規則。
