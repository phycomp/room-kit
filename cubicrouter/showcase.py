"""cubicrouter 展示服務：由 manifest 產生可交付給創客的靜態展示頁。

展示頁只引用本機 render，不載入遠端 CDN，也不做任何金流動作。
"""

from __future__ import annotations

import html
import json
import os
from pathlib import Path

from .listing_router import load_manifest


def _relative_src(target: Path, base: Path) -> str:
    return os.path.relpath(target, base).replace(os.sep, "/")


def render_html(
    manifest: dict,
    view_src: str,
    creator: str,
    title: str,
) -> str:
    name = html.escape(manifest["name"])
    heading = html.escape(title or f"{name}｜模組化家庭空間套件")
    maker = html.escape(creator or "獨立創作者")
    disclaimer = html.escape(manifest["disclaimer"])
    categories: dict[str, list[str]] = {}
    for module in manifest["modules"]:
        categories.setdefault(module.get("category", "other"), []).append(
            html.escape(module.get("label", module.get("key", "")))
        )
    cards = []
    for category, labels in categories.items():
        items = "".join(f"<li>{label}</li>" for label in labels)
        cards.append(
            f'<section class="card"><h3>{html.escape(category)}</h3><ul>{items}</ul></section>'
        )
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{heading}</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 0; background: #101418; color: #e8eef2; }}
main {{ max-width: 960px; margin: 0 auto; padding: 32px 20px 64px; }}
h1 {{ font-size: 2rem; margin-bottom: 4px; }}
.meta {{ color: #9fb2bf; margin-bottom: 24px; }}
figure {{ margin: 0 0 28px; }}
img {{ width: 100%; border-radius: 12px; display: block; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }}
.card {{ background: #192127; border-radius: 12px; padding: 16px; }}
.card h3 {{ margin: 0 0 8px; color: #7fd1c1; text-transform: capitalize; }}
ul {{ margin: 0; padding-left: 20px; }}
.disclaimer {{ border-left: 4px solid #e0a458; padding-left: 12px; color: #e8c79a; }}
footer {{ margin-top: 32px; color: #80929e; font-size: .9rem; }}
</style>
</head>
<body>
<main>
<h1>{heading}</h1>
<p class="meta">製作：{maker} ｜ 模組數：{manifest['module_count']} ｜ 頂點：{manifest.get('total_vertices', 0)}</p>
<figure><img src="{html.escape(view_src, quote=True)}" alt="{name} 預覽"></figure>
<div class="grid">{''.join(cards)}</div>
<p class="disclaimer">{disclaimer}</p>
<footer>cubicrouter 展示服務 ｜ 展示與報價用，不含交易功能</footer>
</main>
</body>
</html>
"""


def render_card(manifest: dict, creator: str, title: str) -> str:
    lines = [
        f"# {title or manifest['name']}",
        "",
        f"- 製作：{creator or '獨立創作者'}",
        f"- 模組數：{manifest['module_count']}",
        f"- 頂點／面：{manifest.get('total_vertices', 0)} / {manifest.get('total_polygons', 0)}",
        f"- 免責宣告：{manifest['disclaimer']}",
        "",
        "## 模組",
        "",
    ]
    for module in manifest["modules"]:
        size = " × ".join(str(v) for v in module.get("size_m", []))
        lines.append(
            f"- **{module.get('label', module.get('key', ''))}**"
            f"（{module.get('category', 'other')}，{size} m）"
        )
    lines += [
        "",
        "## 授權",
        "",
        "- 個人使用：可展示與學習，不得轉售檔案。",
        "- 商業列印轉售：可銷售實體品，需標註來源。",
        "- 延伸授權：可客製與批量生產；禁止在 Amazon 轉售，需另行簽署。",
        "",
        "## 聯絡",
        "",
        "請透過創客社群或工作坊窗口聯絡；本展示頁不處理付款。",
        "",
    ]
    return "\n".join(lines)


def build_showcase(
    manifest_path: str | Path,
    assets_dir: str | Path,
    out_dir: str | Path,
    creator: str = "",
    title: str = "",
) -> dict:
    manifest = load_manifest(manifest_path)
    asset_root = Path(assets_dir).resolve()
    output = Path(out_dir).resolve()
    show_dir = output / "showcase"
    show_dir.mkdir(parents=True, exist_ok=True)

    views = [v for v in manifest.get("views", []) if (asset_root / v).is_file()]
    if not views:
        raise ValueError("manifest 沒有可用的預覽圖")
    view_src = _relative_src(asset_root / views[0], show_dir)

    html_path = show_dir / "index.html"
    card_path = show_dir / "model-card.md"
    html_path.write_text(
        render_html(manifest, view_src, creator, title), encoding="utf-8"
    )
    card_path.write_text(render_card(manifest, creator, title), encoding="utf-8")
    return {"html": str(html_path), "card": str(card_path), "view": views[0]}


__all__ = ["build_showcase", "render_html", "render_card"]
