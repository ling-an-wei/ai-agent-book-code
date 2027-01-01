"""把依賴、呼叫、維護提示與文件草稿建立在同一份程式碼快照上。"""

import ast
from collections import Counter
from pathlib import Path

from radon.complexity import cc_visit

from shared.code_parser import Snapshot, scan_project
from shared.graph_builder import build_relations, dependency_view, find_calls


ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "examples" / "sample_project"
CONTROL_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.Match)


def _control_depth(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    def visit(node: ast.AST, depth: int) -> int:
        if node is not function and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return depth
        level = depth + (1 if isinstance(node, CONTROL_NODES) else 0)
        return max([level, *(visit(child, level) for child in ast.iter_child_nodes(node))])
    return max((visit(node, 0) for node in function.body), default=0)


def api_candidates(snapshot: Snapshot) -> list[dict]:
    candidates = []
    allowed = {"app": {"route", "get", "post", "put", "delete"},
               "mcp": {"tool"}}
    for entry in snapshot.files:
        for function in ast.walk(entry.tree):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in function.decorator_list:
                called = decorator.func if isinstance(decorator, ast.Call) else decorator
                if not isinstance(called, ast.Attribute) or not isinstance(called.value, ast.Name):
                    continue
                owner, method = called.value.id, called.attr
                if method not in allowed.get(owner, set()):
                    continue
                route = None
                if isinstance(decorator, ast.Call) and decorator.args:
                    first = decorator.args[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        route = first.value
                candidates.append({"檔案": entry.relative, "行號": function.lineno,
                                   "函式": function.name, "類型": "MCP 工具候選" if owner == "mcp" else "路由候選",
                                   "裝飾器": f"{owner}.{method}", "路徑": route,
                                   "非同步": isinstance(function, ast.AsyncFunctionDef)})
    return sorted(candidates, key=lambda x: (x["檔案"], x["行號"], x["裝飾器"]))


def review_signals(snapshot: Snapshot, *, complexity_limit: int = 4,
                   length_limit: int = 10, depth_limit: int = 3) -> dict:
    if min(complexity_limit, length_limit, depth_limit) < 1:
        raise ValueError("提示門檻須大於零")
    flags: list[dict] = []
    for entry in snapshot.files:
        blocks = []
        for block in cc_visit(entry.source):
            blocks.extend(block.methods if hasattr(block, "methods") else [block])
        complexity = {block.lineno: block.complexity for block in blocks}
        for node in ast.walk(entry.tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            position = {"檔案": entry.relative, "行號": node.lineno, "函式": node.name}
            span = (node.end_lineno or node.lineno) - node.lineno + 1
            depth = _control_depth(node)
            cc = complexity.get(node.lineno)
            if cc is not None and cc > complexity_limit:
                flags.append({**position, "訊號": "圈複雜度", "數值": cc,
                              "門檻": f">{complexity_limit}"})
            if span > length_limit:
                flags.append({**position, "訊號": "函式實體跨度", "數值": span,
                              "門檻": f">{length_limit}"})
            if depth > depth_limit:
                flags.append({**position, "訊號": "控制結構深度", "數值": depth,
                              "門檻": f">{depth_limit}"})
    counts = Counter(flag["檔案"] for flag in flags)
    return {"門檻": {"圈複雜度": complexity_limit, "函式實體跨度": length_limit,
                   "控制結構深度": depth_limit},
            "提示": sorted(flags, key=lambda x: (x["檔案"], x["行號"], x["訊號"])),
            "人工檢視順序": [{"檔案": path, "提示數": count}
                       for path, count in sorted(counts.items(), key=lambda x: (-x[1], x[0]))],
            "限制": "門檻只為教學設定；提示不是技術債金額、品質分數或上線判定"}


def analyze(project_path: Path = SAMPLE) -> dict:
    snapshot = scan_project(project_path)
    relations = build_relations(snapshot)
    return {
        "資料性質": "本書編寫的虛構商店範例程式碼" if snapshot.root == SAMPLE.resolve() else "使用者指定的本機程式碼",
        "快照_SHA256": snapshot.sha256,
        "狀態": snapshot.status,
        "掃描": {"符合範圍的檔案數": snapshot.eligible_files,
               "成功解析檔案數": len(snapshot.files),
               "失敗": snapshot.failures, "排除": snapshot.ignored},
        "模組明細": [{"模組": entry.module, "檔案": entry.relative, "實體行數": entry.lines,
                 "SHA256": entry.sha256} for entry in snapshot.files],
        "依賴": dependency_view(relations),
        "呼叫查詢_get_user": find_calls(snapshot, relations, "get_user"),
        "介面候選": api_candidates(snapshot),
        "維護提示": review_signals(snapshot),
        "限制": "只解析 Python 原始碼，不執行專案；導入邊與呼叫對應不代表執行時行為",
    }
