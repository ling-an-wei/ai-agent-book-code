# 第 8 章：程式結構與維護提示

本目錄提供以虛構商店為情境的 Python 範例專案、靜態分析、結構文件草稿與五項唯讀 MCP 工具。範例專案不包含真實帳戶或企業程式碼。MCP Server 公開工具；是否讓模型選用工具，由 Host 決定。

需要 Python 3.10 以上。於本目錄執行：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v test_analysis
.venv/bin/python analysis_cli.py overview --brief
.venv/bin/python analysis_cli.py dependencies --brief
.venv/bin/python analysis_cli.py calls --brief
.venv/bin/python analysis_cli.py maintenance --brief
.venv/bin/python analysis_cli.py document --output code-structure-draft.md
.venv/bin/python verify_mcp.py
.venv/bin/python model_host.py impact --env .env
.venv/bin/python model_host.py calls --env .env
```

`analysis_cli.py` 預設掃描 `examples/sample_project`。若要試自己的本機 Python 專案，可在命令後加 `--project /path/to/project`；命令列只讀原始碼，`document --output` 才會在指定路徑新建草稿，已有檔案時拒絕覆蓋。`mcp_server.py` 固定只掃描本章的虛構商店範例專案，不接受 Host 傳入檔案路徑。服務啟動命令是 `.venv/bin/python mcp_server.py`，傳輸方式為 stdio。

模型問答前，將 `.env.example` 複製成 `.env`，設定 `BASE_URL`、`API_KEY`、`MODEL_NAME`。服務需支援 OpenAI 相容的 Chat Completions 工具呼叫與 JSON 回答。`model_host.py` 讓模型從五項工具選一項，Host 真正呼叫 MCP 工具，再以工具結果精確核對模型回傳的模組集合或呼叫歧義。多列模組、漏列模組或把候選說成確定故障會報錯；模型結果仍須由維護者審核。密鑰只留在本機，勿將 `.env` 放入發行包。

上述虛擬環境命令示範 macOS／Linux。Windows 請把 `.venv/bin/python` 換成 `.venv\Scripts\python.exe`，並自行選擇適用的專案及輸出路徑。

掃描限制為最多 80 個 Python 檔案、每檔 256000 位元組。忽略 `.venv`、`build`、`dist` 等產物與符號連結。輸出列出解析失敗檔案、成功覆蓋及快照雜湊；失敗時的其餘結果是部分結果。相對匯入、靜態導入圖與同名呼叫的對應仍有靜態分析限制，不能當作執行時呼叫圖。圈複雜度、函式跨度與控制深度只供安排人工檢視，不是技術債金額或品質分數。結構草稿缺少業務決策理由、執行時路由、權限與部署資訊，發布前須由維護者補充和核對。
