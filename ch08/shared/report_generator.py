"""把同一份分析快照整理成可人工修訂的結構文件。"""

from pathlib import Path


def structure_draft(report: dict) -> str:
    lines = ["# 程式結構草稿", "", "本文件由 Python 靜態掃描產生；需由維護者核對。", "",
             f"快照 SHA-256：`{report['快照_SHA256']}`", f"掃描狀態：{report['狀態']}", "",
             "## 模組與檔案", ""]
    for module in report["模組明細"]:
        lines.append(f"- `{module['模組']}`：`{module['檔案']}`（{module['實體行數']} 行）")
    lines.extend(["", "## 靜態導入關係", ""])
    for edge in report["依賴"]["依賴邊"]:
        lines.append(f"- `{edge['來源']}` → `{edge['目標']}`")
    if not report["依賴"]["依賴邊"]:
        lines.append("- 在成功解析的檔案中未找到本地模組導入邊。")
    lines.extend(["", "## 介面裝飾器候選", ""])
    for item in report["介面候選"]:
        lines.append(f"- `{item['檔案']}:{item['行號']}`：`{item['裝飾器']}` → `{item['函式']}`")
    if not report["介面候選"]:
        lines.append("- 未偵測到本例支援的裝飾器形式。")
    lines.extend(["", "## 尚需人工補充", "", "- 模組的業務責任與決策理由。",
                  "- 動態載入、依賴注入、執行時路由與外部服務。",
                  "- 實際權限、資料流、部署方式、測試與變更審核。",
                  "- 解析失敗檔案及未解析匯入對結論的影響。", ""])
    if report["掃描"]["失敗"]:
        lines.extend(["## 解析失敗", ""])
        for item in report["掃描"]["失敗"]:
            lines.append(f"- `{item['檔案']}`：{item['錯誤類型']}，第 {item['行號']} 行")
        lines.append("")
    return "\n".join(lines)


def save_draft(report: dict, path: Path) -> Path:
    target = Path(path)
    if target.exists():
        raise FileExistsError(f"拒絕覆蓋既有文件：{target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(structure_draft(report), encoding="utf-8")
    return target
