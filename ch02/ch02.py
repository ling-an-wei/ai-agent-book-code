"""第二章的索引、檢索、評估與知識問答入口。"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request

import truststore
from pathlib import Path

from rag_core import ROOT, KnowledgeSearch, build_index, read_json, retrieval_metrics, supported_by_evidence


def load_env(path: Path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def generate_answer(query: str, rows: list[dict], env_path: Path) -> str:
    load_env(env_path)
    base, key, model = [os.environ.get(name, "") for name in ("BASE_URL", "API_KEY", "MODEL_NAME")]
    if not all((base, key, model)):
        raise ValueError("請在 .env 設定 BASE_URL、API_KEY 與 MODEL_NAME。")
    context = "\n".join(f'[{row["id"]}] {row["document"]["title"]}：{row["document"]["text"]}' for row in rows)
    payload = {"model": model, "temperature": 0, "messages": [
        {"role": "system", "content": "僅根據提供的資料回答。每項事實標示來源編號，例如 [K02]。資料不足時明說無法確認，不得編造數據。使用繁體中文。"},
        {"role": "user", "content": f"問題：{query}\n資料：\n{context}"}
    ]}
    request = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}, method="POST")
    try:
        truststore.inject_into_ssl()
        with urllib.request.urlopen(request, timeout=30) as response:
            answer = json.load(response)["choices"][0]["message"]["content"] or ""
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"模型服務回傳 HTTP {exc.code}，請檢查端點及設定。") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError("無法連線模型服務，請檢查網路、端點與系統憑證。") from exc
    allowed_ids = {row["id"] for row in rows}
    cited = set(re.findall(r"\[([A-Z]\d+)\]", answer))
    if not cited or not cited.issubset(allowed_ids):
        return answer + "\n\n引用編號未通過檢查，請人工核對原文。"
    return answer


def print_rows(rows):
    for row in rows:
        print(f'{row["id"]}　{row["document"]["title"]}　路徑：{",".join(row["routes"])}　相似度：{row["similarity"]:.4f}　MMR：{row["mmr_score"]:.4f}')


def main():
    parser = argparse.ArgumentParser(description="第二章知識檢索與問答")
    parser.add_argument("action", choices=["build", "search", "evaluate", "ask", "sales"])
    parser.add_argument("query", nargs="?", default="華東童裝第二季銷售額是多少？")
    parser.add_argument("--access", choices=["public", "sales"], default="sales")
    parser.add_argument("--env", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    if args.action == "build":
        print(f"已建立索引，文件數：{build_index()}")
        return
    if args.action == "sales" and args.access != "sales":
        print("無權讀取銷售資料。")
        return
    search = KnowledgeSearch()
    allowed = {"public"} if args.access == "public" else {"public", "sales"}
    if args.action == "sales":
        sales = read_json(ROOT / "data" / "sales_data.json")
        first, second = sales["Q1"], sales["Q2"]
        if first <= 0 or second < 0:
            raise ValueError("銷售額須符合非負數要求，且第一季不得為零。")
        for doc_id, amount in (("K01", first), ("K02", second)):
            if str(amount) not in search.by_id[doc_id]["text"]:
                raise ValueError(f"{doc_id} 與銷售數據不一致。")
        rows = search.hybrid_search("華東童裝第二季銷售額是多少？", allowed)
        if not {"K01", "K02"}.issubset({r["id"] for r in rows}):
            print("資料不足，無法產生季度比較。")
            return
        rule_rows = search.hybrid_search("補貨前需要檢查什麼？", allowed)
        if "K04" not in {r["id"] for r in rule_rows}:
            print("缺少採購規則，無法產生後續提醒。")
            return
        print(f"第一季：{first} 元 [K01]")
        print(f"第二季：{second} 元 [K02]")
        print(f"季度成長率：{(second - first) / first * 100:.2f}%")
        print("採購建議：須先核對庫存、退貨率與交期 [K04]。")
        return
    if args.action == "evaluate":
        records = read_json(ROOT / "data" / "evaluation.json")
        start = time.perf_counter()
        keyword = retrieval_metrics(records, lambda q: [r["id"] for r in search.keyword_search(q, allowed)])
        vector = retrieval_metrics(records, lambda q: [r["id"] for r in search.vector_search(q, allowed)])
        hybrid = retrieval_metrics(records, lambda q: [r["id"] for r in search.hybrid_search(q, allowed)])
        print("關鍵字基線：", json.dumps(keyword, ensure_ascii=False))
        print("向量檢索：", json.dumps(vector, ensure_ascii=False))
        print("融合與 MMR：", json.dumps(hybrid, ensure_ascii=False))
        no_answer = next(r for r in records if not r["answerable"])
        rows = search.hybrid_search(no_answer["query"], allowed)
        print("無答案測試：", "拒答" if not supported_by_evidence(no_answer["query"], rows) else "需人工核對")
        print(f"評估耗時：{time.perf_counter() - start:.2f} 秒")
        return
    rows = search.hybrid_search(args.query, allowed)
    print_rows(rows)
    if not supported_by_evidence(args.query, rows):
        print("資料不足，無法確認答案。")
        return
    if args.action == "ask":
        print("\n回答：" + generate_answer(args.query, rows, args.env))


if __name__ == "__main__":
    main()
