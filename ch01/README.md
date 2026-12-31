# 第 1 章配套程式

## 安裝

需要 Python 3.10 以上版本與 uv。在本目錄執行下列命令。

~~~sh
uv sync --frozen
uv run python3 inspect_service.py
uv run python3 mcp_chart_client/client.py --offline
~~~

檢查命令會列出工具、資源、提示範本與協議版本。離線模式會啟動 MCP Server、列出工具，並將圖片寫入 chartgen/charts。若要變更圖片位置，可設定 CHART_OUTPUT_DIR。

## 產生銷售報表

~~~sh
uv run python3 analyze_report.py examples/sales.txt --html report.html
~~~

開啟 report.html 即可查看圖表與銷售量。輸入檔每行包含一個月份與銷售量，月份須從 1 月依序排列。

## 使用模型

將 .env.example 複製為 .env，填入 BASE_URL、API_KEY 與 MODEL_NAME。BASE_URL 須包含服務商要求的版本路徑；若服務端點不使用版本前綴，填入服務根網址即可。請勿將 .env 提交至版本控制系統。

~~~sh
uv run python3 mcp_chart_client/client.py
uv run python3 analyze_report.py examples/sales.txt --summary --html report.html
~~~

這兩個命令會將範例訊息或工具結果傳送至設定的模型服務，可能產生費用。請使用可對外傳送的測試資料。

## 執行測試

~~~sh
uv run python3 -m unittest discover -s tests -v
~~~

測試包含本機 MCP 連線、報表輸入檢查及模擬模型回覆。執行測試不需要 API 金鑰。
