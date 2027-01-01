"""每個命令對應書中的一個可觀察步驟。"""

import argparse
import json
from pathlib import Path

from model_brief import model_brief
from research import (
    compare_periods, compare_products, feedback_summary, record_feedback,
    respondent_summary, review_candidates, seed, topic_groups,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="虛構產品資料研究案例")
    parser.add_argument("--db", type=Path, default=Path(__file__).resolve().parent / "research.sqlite3")
    parser.add_argument("--json", action="store_true", help="以 JSON 輸出完整結果")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("seed", help="明確建立資料庫並匯入合成回饋")
    rec = sub.add_parser("record", help="記錄單筆回饋；輸入為 JSON 檔")
    rec.add_argument("json_file", type=Path)
    for name in ("summary", "groups", "candidates"):
        p = sub.add_parser(name)
        p.add_argument("start")
        p.add_argument("end")
        if name == "candidates":
            p.add_argument("--minimum", type=int, default=2)
    period = sub.add_parser("periods")
    for name in ("first_start", "first_end", "second_start", "second_end"):
        period.add_argument(name)
    respondent = sub.add_parser("respondent")
    respondent.add_argument("respondent_id")
    products = sub.add_parser("products")
    products.add_argument("product_ids", nargs="+")
    brief = sub.add_parser("brief", help="讓真實模型從候選證據提出待核查假說")
    brief.add_argument("start")
    brief.add_argument("end")
    brief.add_argument("--minimum", type=int, default=2)
    brief.add_argument("--env", type=Path, default=Path(__file__).resolve().parent / ".env")
    args = parser.parse_args()
    try:
        if args.action == "seed":
            result = {"imported_sample_rows": seed(args.db), "db": str(args.db)}
        elif args.action == "record":
            result = record_feedback(args.db, json.loads(args.json_file.read_text(encoding="utf-8")))
        elif args.action == "summary":
            result = feedback_summary(args.db, args.start, args.end)
        elif args.action == "groups":
            result = topic_groups(args.db, args.start, args.end)
        elif args.action == "periods":
            result = compare_periods(args.db, args.first_start, args.first_end,
                                     args.second_start, args.second_end)
        elif args.action == "respondent":
            result = respondent_summary(args.db, args.respondent_id)
        elif args.action == "products":
            result = compare_products(args.product_ids)
        elif args.action == "brief":
            result = model_brief(args.db, args.start, args.end, args.minimum, args.env)
        else:
            result = review_candidates(args.db, args.start, args.end, args.minimum)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"輸入錯誤：{exc}\n")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.action == "seed":
        print(f"已匯入 {result['imported_sample_rows']} 筆合成回饋。")
    elif args.action == "record":
        print(f"{result['feedback_id']}：{result['status']}")
    elif args.action == "summary":
        print(f"期間：{' 至 '.join(result['period'])}")
        print(f"回饋：{result['feedback_count']} 筆；受訪者：{result['respondent_count']} 人")
        print("主題：" + "、".join(f"{name} {count}" for name, count in result["by_topic"].items()))
        print("情緒標籤：" + "、".join(f"{name} {count}" for name, count in result["by_sentiment"].items()))
        print("來源：" + "、".join(f"{name} {count}" for name, count in result["by_channel"].items()))
    elif args.action == "periods":
        print(f"第一段：{' 至 '.join(result['first']['period'])}，{result['first']['feedback_count']} 筆")
        print(f"第二段：{' 至 '.join(result['second']['period'])}，{result['second']['feedback_count']} 筆")
        print(f"已記錄筆數差：{result['count_difference']:+d}")
        print(result["caution"])
    elif args.action == "groups":
        for row in result:
            print(f"{row['topic']}：{row['feedback_count']} 筆，{row['respondent_count']} 人，"
                  f"負面 {row['negative_count']} 筆；來源 ID：{', '.join(row['feedback_ids'])}")
    elif args.action == "respondent":
        print(f"{result['respondent_id']}：{result['feedback_count']} 筆已記錄回饋")
        for row in result["observations"]:
            print(f"  {row['feedback_id']} {row['submitted_on']} {row['topic']}／{row['sentiment']}")
        print(result["caution"])
    elif args.action == "products":
        print(f"資料來源：{result['source']}；資料日期：{result['as_of']}")
        for row in result["products"]:
            print(f"{row['product_id']} {row['name']}：{'、'.join(row['features'])}")
        print(result["caution"])
    elif args.action == "brief":
        for row in result["candidates"]:
            print(f"程式計數：{row['topic']}負面 {row['negative_feedback_count']} 筆，"
                  f"涉及 {row['respondent_count']} 人；證據 {', '.join(row['evidence_ids'])}")
        if not result["hypotheses"]:
            print("沒有達到門檻的候選，未呼叫模型。")
        else:
            print("模型提出的待核查假說：")
            for index, item in enumerate(result["hypotheses"], 1):
                print(f"{index}. {item['question']} [{', '.join(item['evidence_ids'])}]")
                print(f"   核查：{item['verification_step']}")
    else:
        if not result:
            print("沒有達到門檻的待核查主題。")
        for row in result:
            print(f"{row['topic']}：負面 {row['negative_feedback_count']} 筆，"
                  f"涉及 {row['respondent_count']} 人")
            print(f"證據 ID：{', '.join(row['evidence_ids'])}")
            print(f"下一步：{row['next_step']}")


if __name__ == "__main__":
    main()
