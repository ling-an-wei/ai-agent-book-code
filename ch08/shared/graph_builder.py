"""從明確可解析的 import 建圖；呼叫位置只做保守的靜態對應。"""

import ast

import networkx as nx

from shared.code_parser import Snapshot


def _base_module(importer: str, is_package: bool, node: ast.ImportFrom) -> str | None:
    if node.level == 0:
        return node.module or ""
    package = importer.split(".") if is_package else importer.split(".")[:-1]
    upward = node.level - 1
    if upward > len(package):
        return None
    prefix = package[:len(package) - upward]
    return ".".join([*prefix, *node.module.split(".")]) if node.module else ".".join(prefix)


def build_relations(snapshot: Snapshot) -> dict:
    by_module = {entry.module: entry for entry in snapshot.files}
    if len(by_module) != len(snapshot.files):
        raise ValueError("多個來源檔對應同一模組名稱，請先整理專案")
    functions = {
        entry.module: {node.name for node in entry.tree.body
                       if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for entry in snapshot.files
    }
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted(by_module))
    edges: set[tuple[str, str]] = set()
    unresolved_imports: list[dict] = []
    bindings: dict[str, dict[str, tuple[str, str]]] = {}
    for entry in snapshot.files:
        bound: dict[str, tuple[str, str]] = {}
        for node in ast.walk(entry.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = alias.name
                    if target in by_module:
                        if target != entry.module:
                            edges.add((entry.module, target))
                        if alias.asname:
                            bound[alias.asname] = ("module", target)
            elif isinstance(node, ast.ImportFrom):
                base = _base_module(entry.module, entry.is_package, node)
                if base is None:
                    unresolved_imports.append({"檔案": entry.relative, "行號": node.lineno,
                                               "匯入": "超出套件層級的相對匯入"})
                    continue
                matched = False
                for alias in node.names:
                    submodule = f"{base}.{alias.name}" if base else alias.name
                    local_module = submodule if submodule in by_module else base if base in by_module else None
                    if local_module:
                        matched = True
                        if local_module != entry.module:
                            edges.add((entry.module, local_module))
                        key = alias.asname or alias.name
                        if submodule in by_module:
                            bound[key] = ("module", submodule)
                        elif alias.name in functions.get(base, set()):
                            bound[key] = ("function", f"{base}:{alias.name}")
                if node.level and not matched:
                    unresolved_imports.append({"檔案": entry.relative, "行號": node.lineno,
                                               "匯入": "." * node.level + (node.module or "")})
        bindings[entry.module] = bound
    graph.add_edges_from(sorted(edges))
    cycles = sorted([sorted(component) for component in nx.strongly_connected_components(graph)
                     if len(component) > 1])
    return {
        "模組": sorted(by_module),
        "依賴邊": [{"來源": source, "目標": target, "關係": "靜態 import"}
                 for source, target in sorted(edges)],
        "循環群組": cycles,
        "未解析本地匯入": sorted(unresolved_imports, key=lambda x: (x["檔案"], x["行號"])),
        "圖": graph,
        "綁定": bindings,
        "函式": functions,
    }


def find_calls(snapshot: Snapshot, relations: dict, name: str) -> dict:
    if not name.isidentifier():
        raise ValueError("函式名稱須為 Python 識別字")
    definitions = []
    resolved = []
    ambiguous = []
    functions = relations["函式"]
    for entry in snapshot.files:
        for node in ast.walk(entry.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                definitions.append({"檔案": entry.relative, "行號": node.lineno,
                                    "函式": f"{entry.module}:{name}",
                                    "非同步": isinstance(node, ast.AsyncFunctionDef)})
            if not isinstance(node, ast.Call):
                continue
            target = None
            expression = ast.unparse(node.func)
            bound = relations["綁定"][entry.module]
            if isinstance(node.func, ast.Name):
                symbol = node.func.id
                if symbol in bound and bound[symbol][0] == "function":
                    target = bound[symbol][1]
                elif symbol in functions[entry.module]:
                    target = f"{entry.module}:{symbol}"
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                base = node.func.value.id
                if base in bound and bound[base][0] == "module":
                    imported_module = bound[base][1]
                    if node.func.attr in functions.get(imported_module, set()):
                        target = f"{imported_module}:{node.func.attr}"
            item = {"檔案": entry.relative, "行號": node.lineno, "呼叫式": expression[:80]}
            if target and target.endswith(":" + name):
                resolved.append({**item, "靜態對應": target})
            elif expression.split(".")[-1] == name:
                ambiguous.append({**item, "原因": "無法由目前導入與名稱綁定證實目標"})
    key = lambda item: (item["檔案"], item["行號"], item["呼叫式"])
    return {"查詢函式": name, "定義": sorted(definitions, key=lambda x: (x["檔案"], x["行號"])),
            "可對應呼叫位置": sorted(resolved, key=key),
            "同名但未能對應": sorted(ambiguous, key=key),
            "限制": "靜態名稱對應不涵蓋動態派發、重新綁定與執行時路由"}


def dependency_view(relations: dict) -> dict:
    graph = relations["圖"]
    return {"模組": relations["模組"], "依賴邊": relations["依賴邊"],
            "循環群組": relations["循環群組"],
            "未解析本地匯入": relations["未解析本地匯入"],
            "潛在受影響模組": {module: sorted(nx.ancestors(graph, module))
                           for module in sorted(graph.nodes)},
            "限制": "箭頭方向為匯入者指向被匯入模組；潛在影響只依靜態 import 推估"}
