from pathlib import Path
from uuid import uuid4
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from mcp.server.fastmcp import FastMCP

mcp = FastMCP(name="chartgen")
ROOT = Path(__file__).resolve().parent


def chart_default_config() -> dict:
    return {
        "title": "每月銷售折線圖",
        "figsize": [10, 6],
        "line_color": "#245A91",
        "shape": "o",
    }


@mcp.resource("chart://latest-config")
def chart_config_resource() -> dict:
    return chart_default_config()


def generate_line_chart(data: list[float], title: str = "銷售趨勢",
                        config: dict | None = None) -> str:
    """依月份順序繪製折線圖，回傳圖片路徑。"""
    if not data:
        raise ValueError("銷售資料不可為空。")
    settings = chart_default_config() | (config or {})
    available = {font.name for font in font_manager.fontManager.ttflist}
    for name in ("Songti TC", "Noto Sans CJK TC", "Arial Unicode MS"):
        if name in available:
            plt.rcParams["font.family"] = name
            break
    plt.rcParams["axes.unicode_minus"] = False
    output = Path(os.getenv("CHART_OUTPUT_DIR", str(ROOT / "charts"))).resolve()
    output.mkdir(parents=True, exist_ok=True)
    path = output / f"chart_{uuid4().hex[:8]}.png"
    fig, ax = plt.subplots(figsize=settings["figsize"])
    try:
        ax.plot(range(1, len(data) + 1), data, marker=settings["shape"],
                color=settings["line_color"], linewidth=2)
        ax.set(title=title, xlabel="月份", ylabel="銷售量")
        ax.set_xticks(range(1, len(data) + 1))
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(path, dpi=180)
    finally:
        plt.close(fig)
    return str(path)


@mcp.tool(title="圖表產生")
def draw_chart(data: list[float], title: str = "銷售折線圖") -> str:
    """依月份順序繪製銷售折線圖，回傳圖片路徑。"""
    return generate_line_chart(data, title)


@mcp.tool(title="套用設定產生圖表")
def draw_chart_with_config(data: list[float], title: str | None = None) -> str:
    """使用預設設定繪圖，標題可由呼叫端指定。"""
    config = chart_default_config()
    return generate_line_chart(data, title or config["title"], config)


@mcp.prompt(title="圖表請求範本")
def chart_prompt() -> str:
    return "請依每月銷售量產生折線圖，並回傳圖片路徑。"


if __name__ == "__main__":
    mcp.run(transport="stdio")
