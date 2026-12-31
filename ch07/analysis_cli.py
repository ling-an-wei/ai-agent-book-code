"""以命令列輸出第 7 章決策草案；不寫回原始工作簿。"""

import argparse
import json
from pathlib import Path

from decision import DATA, execution, forecast, incremental, production, zero_based


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=["zero", "incremental", "execution", "forecast", "production"])
    parser.add_argument("--data", type=Path, default=DATA, help="含本章樣本檔案的資料夾")
    parser.add_argument("--brief", action="store_true", help="只印出適合人工核對的摘要")
    args = parser.parse_args()
    root = args.data
    cases = {
        "zero": lambda: zero_based(root / "budget_zero_based.xlsx"),
        "incremental": lambda: incremental(root / "budget_incremental.xlsx"),
        "execution": lambda: execution(root / "budget_execution.xlsx"),
        "forecast": lambda: forecast(root / "sales_history.xlsx"),
        "production": lambda: production(root / "sales_history.xlsx", root / "production_config.json"),
    }
    result = cases[args.case]()
    if not args.brief:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print(f"資料：合成樣本；來源 SHA-256：{result.get('來源_SHA256', result.get('預測來源_SHA256'))[:12]}…")
    if args.case == "zero":
        print(f"申請 {result['申請總額_元']} 元；可配置 {result['可配置額_元']} 元；建議 {result['建議總額_元']} 元")
        for item in result["明細"]:
            print(f"{item['申請編號']} {item['部門']}：申請 {item['申請額_元']}；建議 {item['建議額_元']}")
        print(result["狀態"])
    elif args.case == "incremental":
        print(f"基準：{result['基準年度']} 年實際額 {result['歷史實際總額_元']} 元")
        print(f"{result['申請年度']} 年申請額 {result['新年度申請總額_元']} 元；變動 {result['變動率_百分比']}%")
        print(result["狀態"])
    elif args.case == "execution":
        print(f"截至 {result['截至日期']}；核准額 {result['核准總額_元']} 元")
        print(f"實際額已知覆蓋 {result['實際額已知覆蓋_百分比']}%；整體執行率 {result['整體執行率_百分比']}")
        print(result["狀態"])
    elif args.case == "forecast":
        for item in result["回測"]:
            print(f"{item['方法']}：{item['比較筆數']} 筆；MAE {item['MAE_件']} 件；WAPE {item['WAPE_百分比']}%")
        print(f"選用：{result['選用方法']}（回測誤差較小）")
        print("預測：" + "；".join(f"{x['月份']} {x['基線銷量_件']} 件" for x in result["預測"]))
    elif args.case == "production":
        for item in result["明細"]:
            print(f"{item['月份']}：需求 {item['情境需求_件']}；建議生產 {item['建議生產_件']}；期末庫存 {item['期末庫存_件']}；缺口 {item['未滿足需求_件']}")
        print(result["狀態"])


if __name__ == "__main__":
    main()
