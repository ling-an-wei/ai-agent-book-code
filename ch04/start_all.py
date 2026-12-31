"""依序啟動五個本機服務，檢查 Agent Card，離開時清理子行程。"""

from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from shared.database import init_db

ROOT = Path(__file__).resolve().parent
SERVICES = [
    ("知識查找", "agents.knowledge_retrieval.main", 8001),
    ("產品篩選", "agents.recommendation.main", 8003),
    ("回饋記錄", "agents.feedback.main", 8004),
    ("回饋統計", "agents.feedback_analysis.main", 8005),
    ("客服協調", "agents.coordinator.main", 8000),
]


def port_in_use(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait_for_card(process: subprocess.Popen, port: int, timeout: float = 15) -> None:
    url = f"http://127.0.0.1:{port}/.well-known/agent-card.json"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"服務 {port} 提前退出，請查看 logs 目錄")
        try:
            response = httpx.get(url, headers={"A2A-Protocol-Version": "1.0"}, timeout=1)
            response.raise_for_status()
            card = response.json()
            if any(item.get("protocolVersion") == "1.0" and item.get("protocolBinding") == "JSONRPC"
                   for item in card.get("supportedInterfaces", [])):
                return
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(0.2)
    raise RuntimeError(f"服務 {port} 未在 {timeout} 秒內就緒")


def stop_all(processes: list[subprocess.Popen]) -> None:
    for process in reversed(processes):
        if process.poll() is None:
            process.terminate()
    for process in reversed(processes):
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def main() -> None:
    load_dotenv(ROOT / ".env")
    init_db()
    conflicts = [port for _, _, port in SERVICES if port_in_use(port)]
    if conflicts:
        raise RuntimeError(f"端口已被佔用：{conflicts}")
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    processes: list[subprocess.Popen] = []
    try:
        for name, module, port in SERVICES:
            log_file = (log_dir / f"{port}.log").open("a", encoding="utf-8")
            try:
                process = subprocess.Popen([sys.executable, "-m", module], cwd=ROOT,
                                           stdout=log_file, stderr=subprocess.STDOUT)
            finally:
                log_file.close()
            processes.append(process)
            wait_for_card(process, port)
            print(f"{name}：127.0.0.1:{port} 已就緒", flush=True)
        print("五個服務均可讀取 Agent Card；按 Ctrl+C 結束。", flush=True)
        while True:
            if any(process.poll() is not None for process in processes):
                raise RuntimeError("服務異常退出，請查看 logs 目錄")
            time.sleep(0.5)
    finally:
        stop_all(processes)
        print("服務已停止。", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"啟動失敗：{exc}", file=sys.stderr)
        sys.exit(1)
