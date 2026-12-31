"""逐步執行資料檢查、分析與報告輸出。"""

import argparse
import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from analysis import (ROOT, finance_metrics, finance_report, metric_definition,
                      sales_metrics, sales_report)
from chart_svg import render_sales_svg


def main() -> None:
    parser = argparse.ArgumentParser(description="第 6 章合成資料分析流程")
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("sales", "finance"):
        command = sub.add_parser(action, help=f"驗證並分析{action}工作簿")
        command.add_argument("--input", type=Path)
        command.add_argument("--output", type=Path, default=ROOT / "output")
    note = sub.add_parser("definition", help="按 ID 讀取本章指標定義")
    note.add_argument("metric_id")
    args = parser.parse_args()
    try:
        if args.action == "definition":
            result = metric_definition(args.metric_id)
            print(f"{result['id']} {result['name']}：{result['definition']}")
            print(f"來源：{result['source']}")
            return
        source = args.input or ROOT / "data" / f"{args.action}_sample.xlsx"
        metrics = sales_metrics(source) if args.action == "sales" else finance_metrics(source)
        report = sales_report(metrics) if args.action == "sales" else finance_report(metrics)
        run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6]
        folder = args.output / f"{args.action}-{run_id}"
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (folder / "report.txt").write_text(report, encoding="utf-8")
        if args.action == "sales":
            render_sales_svg(metrics, folder / "sales_chart.svg")
            print(f"銷售資料：{metrics['row_count']} 列；期間：{' 至 '.join(metrics['period'])}")
            print(f"銷售額：{metrics['amount_total']}；銷量：{metrics['volume_total']}")
            print("已產生：metrics.json、report.txt、sales_chart.svg")
        else:
            print(f"財務資料：{metrics['row_count']} 列；期間：{' 至 '.join(metrics['period'])}")
            print(f"營收：{metrics['revenue_total']}；淨利：{metrics['profit_total']}")
            print(f"淨利率：{metrics['profit_margin_pct'] or '不適用'}")
            print("已產生：metrics.json、report.txt")
        print(f"執行編號：{run_id}；來源 SHA-256 前 12 碼：{metrics['sha256'][:12]}")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"資料檢查失敗：{exc}\n")


if __name__ == "__main__":
    main()
