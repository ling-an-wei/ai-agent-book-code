import argparse
import asyncio
import base64
import html
import re
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent


def read_sales(path: Path) -> list[float]:
    """讀取每行一個月份及銷售量的文字檔。"""
    values = []
    for expected, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        match = re.fullmatch(r"(\d{1,2})月:\s*(\d+(?:\.\d+)?)", line.strip())
        if not match or int(match[1]) != expected or expected > 12:
            raise ValueError(f"第 {expected} 行格式或月份順序不正確。")
        values.append(float(match[2]))
    if not values:
        raise ValueError("報表不可為空。")
    return values


def write_html_report(values: list[float], chart_path: Path, output: Path,
                      summary: str | None = None) -> None:
    image = base64.b64encode(chart_path.read_bytes()).decode("ascii")
    rows = "".join(f"<tr><td>{i} 月</td><td>{v:g}</td></tr>"
                   for i, v in enumerate(values, 1))
    title = html.escape("銷售報表分析")
    summary_html = f"<p>{html.escape(summary)}</p>" if summary else ""
    output.write_text(f"""<!doctype html>
<html lang="zh-Hant"><meta charset="utf-8"><title>{title}</title>
<style>
body{{font-family:system-ui,'Heiti TC',sans-serif;color:#202b38;background:#f2f4f6;margin:0}}
main{{max-width:850px;margin:28px auto;background:white;padding:32px 40px;border:1px solid #dce1e6}}
h1{{font-size:26px;margin:0 0 8px}} p{{color:#536477}} img{{width:100%;display:block}}
table{{border-collapse:collapse;width:100%}} td,th{{padding:7px 14px;border-bottom:1px solid #dce1e6;text-align:left}}
</style><main><h1>{title}</h1><p>共 {len(values)} 個月份，銷售總量 {sum(values):g}</p>
<img alt="每月銷售量折線圖" src="data:image/png;base64,{image}">
<table><thead><tr><th>月份</th><th>銷售量</th></tr></thead><tbody>{rows}</tbody></table>
{summary_html}
</main></html>""", encoding="utf-8")


async def main(path: Path, summarize: bool, html_output: Path | None = None) -> None:
    values = read_sales(path)
    async with AsyncExitStack() as stack:
        params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "chartgen/server.py")])
        read, write = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        chart = await session.call_tool("draw_chart", {"data": values, "title": "每月銷售量"})
        if chart.isError:
            raise RuntimeError("圖表工具執行失敗。")
        print(f"已讀取 {len(values)} 個月份")
        print("銷售總量：" + f"{sum(values):g}")
        print("圖表：" + Path(chart.content[0].text).name)
        summary_text = None
        if summarize:
            params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "summarize_text/server.py")])
            r2, w2 = await stack.enter_async_context(stdio_client(params))
            summary = await stack.enter_async_context(ClientSession(r2, w2))
            await summary.initialize()
            result = await summary.call_tool("summarize_text", {"content": path.read_text(encoding="utf-8")})
            if result.isError:
                raise RuntimeError("摘要工具執行失敗。")
            summary_text = result.content[0].text
            print("摘要：" + summary_text)
        if html_output:
            write_html_report(values, Path(chart.content[0].text), html_output, summary_text)
            print("網頁報表：" + html_output.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--summary", action="store_true", help="將報表傳送至已設定的模型服務")
    parser.add_argument("--html", type=Path, help="將分析結果寫為 HTML 報表")
    args = parser.parse_args()
    asyncio.run(main(args.report, args.summary, args.html))
