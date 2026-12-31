"""由已核對的彙總數值繪製無外部腳本的灰階 SVG。"""

from decimal import Decimal
from html import escape
from pathlib import Path


def _label(value: str) -> str:
    return escape(value[:14] + ("…" if len(value) > 14 else ""))


def _axis(x: int, y: int, width: int, height: int, maximum: Decimal) -> list[str]:
    parts = [f'<path d="M{x},{y} V{y-height} M{x},{y} H{x+width}" stroke="#222" fill="none"/>']
    for fraction in (0, 0.5, 1):
        yy = y - height * fraction
        amount = int(maximum * Decimal(str(fraction)))
        parts.append(f'<line x1="{x}" y1="{yy:.1f}" x2="{x+width}" y2="{yy:.1f}" '
                     'stroke="#ccc" stroke-dasharray="3 4"/>')
        parts.append(f'<text x="{x-8}" y="{yy+4:.1f}" text-anchor="end" '
                     f'font-size="12">{amount:,}</text>')
    return parts


def render_sales_svg(metrics: dict, path: Path) -> None:
    """同一份分析結果產生月度折線圖與產品柱狀圖。"""
    months, products = metrics["by_month"], metrics["by_product"]
    if not months or not products:
        raise ValueError("沒有可繪製的彙總資料")
    values = [Decimal(item["amount"]) for item in months + products]
    maximum = max(values)
    if maximum <= 0:
        raise ValueError("銷售額全為零，改用報表檢查資料，不繪製比較圖")
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="390" viewBox="0 0 900 390">',
             '<rect width="900" height="390" fill="white"/>',
             '<g font-family="Noto Sans CJK TC, PingFang TC, Microsoft JhengHei, sans-serif" fill="#111">',
             '<text x="30" y="36" font-size="23" font-weight="bold">合成銷售資料：月度與產品比較</text>',
             '<text x="30" y="61" font-size="13">金額單位為示例元，未指定幣別；縱軸從零開始</text>']
    base_y, top, panel_w = 307, 178, 330
    for left in (92, 535):
        parts.extend(_axis(left, base_y, panel_w, top, maximum))
    parts.append('<text x="92" y="92" font-size="17" font-weight="bold">按月銷售額</text>')
    parts.append('<text x="535" y="92" font-size="17" font-weight="bold">按產品銷售額</text>')
    points = []
    for i, item in enumerate(months):
        x = 92 + panel_w * (i + 0.5) / len(months)
        y = base_y - top * float(Decimal(item["amount"]) / maximum)
        points.append(f"{x:.1f},{y:.1f}")
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#333"/>')
        parts.append(f'<text x="{x:.1f}" y="330" text-anchor="middle" font-size="13">{_label(item["name"])}</text>')
    if len(points) > 1:
        parts.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="#333" stroke-width="2"/>')
    bar_width = panel_w / max(len(products), 1) * 0.5
    for i, item in enumerate(products):
        x = 535 + panel_w * (i + 0.5) / len(products)
        height = top * float(Decimal(item["amount"]) / maximum)
        parts.append(f'<rect x="{x-bar_width/2:.1f}" y="{base_y-height:.1f}" '
                     f'width="{bar_width:.1f}" height="{height:.1f}" fill="#888"/>')
        parts.append(f'<text x="{x:.1f}" y="330" text-anchor="middle" font-size="13">{_label(item["name"])}</text>')
    parts.append('<text x="30" y="373" font-size="12">來源：合成 Excel；數值與來源列見同次執行的 metrics.json</text>')
    parts.append('</g></svg>')
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
