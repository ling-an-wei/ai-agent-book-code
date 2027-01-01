"""在命令列檢查靜態分析與結構草稿。"""

import argparse
import json
from pathlib import Path

from analysis import SAMPLE, analyze
from shared.report_generator import save_draft, structure_draft


def main() -> None:
    parser = argparse.ArgumentParser(description="分析本機 Python 程式碼；預設為本書的虛構商店範例專案")
    parser.add_argument("command", choices=["overview", "dependencies", "calls", "maintenance", "document"])
    parser.add_argument("--project", type=Path, default=SAMPLE)
    parser.add_argument("--output", type=Path, help="document 的輸出路徑；已存在時拒絕覆蓋")
    parser.add_argument("--brief", action="store_true", help="顯示適合終端核對的摘要")
    args = parser.parse_args()
    result = analyze(args.project)
    if args.brief:
        print(f"掃描狀態：{result['狀態']}")
        print(f"快照 SHA-256：{result['快照_SHA256']}")
        scan = result["掃描"]
        print(f"符合範圍 {scan['符合範圍的檔案數']} 檔；成功解析 {scan['成功解析檔案數']} 檔；失敗 {len(scan['失敗'])} 檔")
        if args.command == "overview":
            print("模組：" + "、".join(item["模組"] for item in result["模組明細"]))
        elif args.command == "dependencies":
            for edge in result["依賴"]["依賴邊"]:
                print(f"{edge['來源']} → {edge['目標']}")
            print(f"循環群組：{len(result['依賴']['循環群組'])} 組")
            print("store.users 的潛在受影響模組：" + "、".join(result["依賴"]["潛在受影響模組"].get("store.users", [])))
        elif args.command == "calls":
            calls = result["呼叫查詢_get_user"]
            print(f"get_user：定義 {len(calls['定義'])} 處；可對應呼叫 {len(calls['可對應呼叫位置'])} 處；同名歧義 {len(calls['同名但未能對應'])} 處")
            for item in calls["可對應呼叫位置"]:
                print(f"可對應：{item['檔案']}:{item['行號']} {item['呼叫式']} → {item['靜態對應']}")
            for item in calls["同名但未能對應"]:
                print(f"待核對：{item['檔案']}:{item['行號']} {item['呼叫式']}")
        elif args.command == "maintenance":
            print("教學門檻：圈複雜度 >4；函式實體跨度 >10；控制深度 >3")
            for item in result["維護提示"]["提示"]:
                print(f"{item['檔案']}:{item['行號']} {item['函式']}：{item['訊號']} {item['數值']}")
            print("提示僅供安排人工檢視；不是品質分數。")
        else:
            draft = structure_draft(result)
            print(f"草稿長度：{len(draft.splitlines())} 行；介面候選 {len(result['介面候選'])} 處")
            print("草稿須補：模組責任、動態行為、權限、部署與審核。")
        return
    if args.command == "overview":
        selected = {key: result[key] for key in ("資料性質", "快照_SHA256", "狀態", "掃描", "模組明細")}
    elif args.command == "dependencies":
        selected = result["依賴"]
    elif args.command == "calls":
        selected = result["呼叫查詢_get_user"]
    elif args.command == "maintenance":
        selected = result["維護提示"]
    else:
        selected = structure_draft(result)
        if args.output:
            path = save_draft(result, args.output)
            print(f"已建立結構草稿：{path}")
            return
    print(selected if isinstance(selected, str) else json.dumps(selected, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
