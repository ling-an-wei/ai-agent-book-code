"""限定範圍掃描 Python 專案，保留解析失敗與來源版本。"""

import ast
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path


EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", "build", "dist",
                 "node_modules", ".idea", "output"}
MAX_FILES = 80
MAX_BYTES_PER_FILE = 256_000


class ScanError(ValueError):
    """專案路徑或掃描範圍不符合本例契約。"""


@dataclass(frozen=True)
class SourceFile:
    relative: str
    module: str
    is_package: bool
    source: str
    tree: ast.AST
    lines: int
    sha256: str


@dataclass
class Snapshot:
    root: Path
    files: list[SourceFile]
    failures: list[dict]
    ignored: list[str]
    eligible_files: int
    sha256: str

    @property
    def status(self) -> str:
        return "完整" if not self.failures else "部分結果：有檔案未能解析"


def module_name(relative: Path) -> tuple[str, bool]:
    parts = list(relative.with_suffix("").parts)
    is_package = parts[-1] == "__init__"
    if is_package:
        parts.pop()
    return ".".join(parts), is_package


def scan_project(project_path: Path) -> Snapshot:
    given = Path(project_path).expanduser()
    if given.is_symlink():
        raise ScanError("專案根目錄不可為符號連結")
    try:
        root = given.resolve(strict=True)
    except OSError as error:
        raise ScanError(f"專案根目錄無法讀取：{error}") from error
    if not root.is_dir():
        raise ScanError("專案根目錄必須是資料夾")
    paths: list[Path] = []
    ignored: list[str] = []
    for base, directories, names in os.walk(root, followlinks=False):
        base_path = Path(base)
        kept = []
        for directory in sorted(directories):
            candidate = base_path / directory
            relative = candidate.relative_to(root).as_posix()
            if directory in EXCLUDED_DIRS or directory.startswith(".") or candidate.is_symlink():
                ignored.append(relative + "/")
            else:
                kept.append(directory)
        directories[:] = kept
        for name in sorted(names):
            if not name.endswith(".py"):
                continue
            candidate = base_path / name
            relative = candidate.relative_to(root).as_posix()
            if candidate.is_symlink() or not candidate.is_file():
                ignored.append(relative)
            else:
                paths.append(candidate)
                if len(paths) > MAX_FILES:
                    raise ScanError(f"本例每次最多掃描 {MAX_FILES} 個 Python 檔案")
    if not paths:
        raise ScanError("範圍內沒有可掃描的 Python 檔案")
    entries: list[SourceFile] = []
    failures: list[dict] = []
    digest = hashlib.sha256()
    for path in sorted(paths):
        relative = path.relative_to(root).as_posix()
        raw = None
        try:
            if path.stat().st_size > MAX_BYTES_PER_FILE:
                raise ScanError(f"檔案超過 {MAX_BYTES_PER_FILE} 位元組")
            raw = path.read_bytes()
            source = raw.decode("utf-8")
            tree = ast.parse(source, filename=relative)
        except (OSError, UnicodeError, SyntaxError, ScanError) as error:
            kind = type(error).__name__
            message = error.msg if isinstance(error, SyntaxError) else str(error)
            failures.append({"檔案": relative, "錯誤類型": kind,
                             "行號": error.lineno if isinstance(error, SyntaxError) else None,
                             "說明": message[:120]})
            marker = hashlib.sha256(raw).hexdigest().encode("ascii") if raw is not None else b"UNREADABLE"
            digest.update(relative.encode("utf-8") + b"\0" + marker + b"\0FAILED\0")
            continue
        name, is_package = module_name(path.relative_to(root))
        if not name:
            failures.append({"檔案": relative, "錯誤類型": "ModuleNameError",
                             "行號": None, "說明": "根目錄的 __init__.py 不屬於具名模組"})
            digest.update(relative.encode("utf-8") + b"\0FAILED\0")
            continue
        file_hash = hashlib.sha256(raw).hexdigest()
        digest.update(relative.encode("utf-8") + b"\0" + file_hash.encode("ascii") + b"\0")
        entries.append(SourceFile(relative, name, is_package, source, tree,
                                  len(source.splitlines()), file_hash))
    return Snapshot(root, entries, failures, sorted(ignored), len(paths), digest.hexdigest())
