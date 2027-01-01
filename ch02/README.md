# 第 2 章　企業知識檢索與銷售分析

本章使用為案例編寫的六份虛構知識片段、兩筆關係資料與八個可回答問題。程式先建立向量索引，再根據文件 ID 合併向量與關係路徑。模型檔案及模型服務金鑰均不包含於本資源。

## 執行環境

Python 3.10 以上版本。以下命令在 `ch02` 目錄執行。首次建索引時會下載 `BAAI/bge-small-zh-v1.5`，需要可存取模型來源的網路環境。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python ch02.py build
.venv/bin/python ch02.py search '華東童裝第二季銷售額是多少？'
.venv/bin/python ch02.py evaluate
.venv/bin/python ch02.py sales
.venv/bin/python -m unittest discover -s tests -v
```

macOS 上若模型推論遇到執行緒問題，可在命令前設定 `OMP_NUM_THREADS=1`。索引位於 `index/`，修改知識內容或更換嵌入模型後須重新執行 `build`。

`--access public` 可用於觀察查詢過濾，`sales --access public` 會直接拒絕。範例資料仍保存在同一個本機 JSON 檔案中，這個參數並非檔案存取的安全邊界。正式系統須由資料服務驗證身份與權限。

## 模型問答

將 `.env.example` 複製為 `.env`，填入支援 Chat Completions 的服務端點、金鑰及模型名稱，再執行

```sh
.venv/bin/python ch02.py ask '華東童裝第二季銷售額是多少？'
```

程式會檢查回答中的來源編號。編號存在並不代表每句話都獲得來源支持，使用前仍須核對原文。不可將機密文件放入會傳送到外部服務的測試中。

## 資料與輸出

- `data/knowledge.json` 保存文件、版本及存取範圍。
- `data/relations.json` 保存關係及原始文件 ID。
- `data/evaluation.json` 保存標註問題。
- `data/sales_data.json` 保存合成銷售數值。

`search` 顯示候選 ID、來源路徑、向量相似度及 MMR 選取分數。`evaluate` 輸出 Recall@3 與 MRR。`sales` 以程式計算季度成長率。範例中的季度拒答規則只檢查季度文字，不能通用地判斷所有問題是否有答案。
