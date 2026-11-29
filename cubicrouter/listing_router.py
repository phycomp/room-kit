"""cubicrouter：讀取模組庫 manifest，產生各通路的「可直接貼上」上架包。

限制：Fab / CGTrader / Cults3D / PIXUP 多無公開上傳 API，因此 cubicrouter 只產包，
不自動上傳、不碰金流。列印通路若缺 STL/3MF，會明確標為 needs_derivative。
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Iterable

from .channels import CHANNELS, DEFAULT_CHANNELS, Channel

TITLE_EN = "Modular Home Kit"
LICENSE_TIERS = (
    ("個人使用", "個人專案、學習與展示；不得轉售檔案。"),
    ("商業列印轉售", "可列印並銷售實體品；需標註來源，月費方案另議。"),
    ("延伸授權（禁止 Amazon 轉售）", "可客製與批量生產；禁止在 Amazon 轉售，需另行簽署。"),
)
NO_UPLOAD_TEXT = "不可手動上架以外的自動上傳。"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(path: str | Path) -> dict:
    manifest = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("name", "module_count", "modules", "files", "disclaimer"):
        if key not in manifest:
            raise ValueError("manifest 缺少欄位：" + key)
    return manifest


def _title_zh(manifest: dict) -> str:
    return f"{manifest['name']}｜模組化家庭空間套件"


def _select_assets(manifest: dict, assets_dir: Path, channel: Channel) -> list[str]:
    names: list[str] = []
    for entry in manifest["files"]:
        name = entry["name"]
        if Path(name).suffix.lower() in channel.formats:
            names.append(name)
    return names


def _status(channel: Channel, assets: list[str]) -> str:
    if assets:
        return "ready"
    if channel.market == "print":
        return "needs_derivative"
    return "needs_asset"


def _price(channel: Channel) -> float:
    lo, hi = channel.price_range_usd
    return round((lo + hi) / 2.0, 2)


def _render_markdown(
    manifest: dict,
    channel: Channel,
    assets: list[str],
    assets_dir: Path,
    status: str,
    price: float,
) -> str:
    title_zh = _title_zh(manifest)
    lines = [
        f"# {TITLE_EN} — {channel.name}",
        "",
        "## 基本資料",
        "",
        f"- 模組數：{manifest['module_count']}",
        f"- 頂點／面：{manifest.get('total_vertices', 0)} / {manifest.get('total_polygons', 0)}",
        f"- 單位：{manifest.get('units', 'meter')}",
        f"- 免責宣告：{manifest['disclaimer']}",
        "",
        "## 標題（繁中）",
        "",
        title_zh,
        "",
        "## 標題（英文）",
        "",
        f"{TITLE_EN} — Modular Interior Modules for Games, Render and Making",
        "",
        "## 描述（繁中）",
        "",
        (
            f"{title_zh} 以本機 Blender 程序化產生，"
            f"含 {manifest['module_count']} 個可重組模組；原型只建一次，"
            "模組庫與樣品共用 mesh data。適合快速配置、預覽與客製報價。"
        ),
        "",
        "## 描述（英文）",
        "",
        (
            f"{TITLE_EN} is a headless-Blender modular interior kit with "
            f"{manifest['module_count']} reusable modules. Prototypes are built once "
            "and shared by linked copies across the library and sample scene."
        ),
        "",
        "## 檔案",
        "",
    ]
    if assets:
        for name in assets:
            path = assets_dir / name
            size = path.stat().st_size if path.is_file() else 0
            digest = _sha256(path) if path.is_file() else "missing"
            lines.append(f"- `{name}` — {size} bytes — sha256 `{digest}`")
    else:
        lines.append("- （尚無符合此通路格式的檔案，見「缺失項目」）")
    lines += ["", "## 授權分層", ""]
    for label, detail in LICENSE_TIERS:
        lines.append(f"- **{label}**：{detail}")
    lines += [
        "",
        "## 定價建議",
        "",
        f"USD {channel.price_range_usd[0]:.0f}–{channel.price_range_usd[1]:.0f}（建議 {price:.0f}）；"
        f"平台分潤參考：{channel.payout}。費率上架前須重查官方頁。",
        "",
        "## 上架限制",
        "",
        f"- {NO_UPLOAD_TEXT}",
        f"- {channel.note}",
        f"- 接受格式：{', '.join(channel.formats)}",
        "",
    ]
    if status == "needs_derivative":
        lines += [
            "## 缺失項目",
            "",
            (
                "needs_derivative：目前 manifest 沒有 STL/3MF，"
                "不能直接上架列印通路。請先以 Blender 匯出 STL/3MF 並通過驗證，"
                "再重新執行 cubicrouter。"
            ),
            "",
        ]
    elif status == "needs_asset":
        lines += [
            "## 缺失項目",
            "",
            "needs_asset：目前沒有符合此通路的格式；請先從 .blend 匯出對應檔案。",
            "",
        ]
    lines += [
        "## 預覽圖（相對於 assets 目錄）",
        "",
    ]
    for view in manifest.get("views", []):
        lines.append(f"- `{view}`")
    lines.append("")
    return "\n".join(lines)


def build_packages(
    manifest_path: str | Path,
    assets_dir: str | Path,
    out_dir: str | Path,
    channels: Iterable[str] | None = None,
) -> dict:
    """產生上架包，回傳 index 描述。"""
    manifest = load_manifest(manifest_path)
    asset_root = Path(assets_dir).resolve()
    output = Path(out_dir).resolve()
    keys = list(channels) if channels is not None else list(DEFAULT_CHANNELS)
    selected: list[Channel] = []
    for key in keys:
        if key not in CHANNELS:
            raise ValueError("未知通路：" + key)
        selected.append(CHANNELS[key])

    (output / "packages").mkdir(parents=True, exist_ok=True)
    (output / "assets").mkdir(parents=True, exist_ok=True)

    packages: list[dict] = []
    for channel in selected:
        assets = _select_assets(manifest, asset_root, channel)
        status = _status(channel, assets)
        price = _price(channel)
        pkg_dir = output / "packages" / channel.key
        pkg_dir.mkdir(parents=True, exist_ok=True)

        listing = {
            "channel": channel.key,
            "channel_name": channel.name,
            "market": channel.market,
            "manifest": manifest["name"],
            "title_zh": _title_zh(manifest),
            "title_en": TITLE_EN,
            "assets": assets,
            "status": status,
            "price_usd": price,
            "payout": channel.payout,
            "formats": list(channel.formats),
            "upload_api": channel.upload_api,
            "license_tiers": [label for label, _ in LICENSE_TIERS],
            "note": channel.note,
            "disclaimer": manifest["disclaimer"],
        }
        (pkg_dir / "listing.json").write_text(
            json.dumps(listing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (pkg_dir / "listing.md").write_text(
            _render_markdown(manifest, channel, assets, asset_root, status, price),
            encoding="utf-8",
        )
        for name in assets:
            src = asset_root / name
            if src.is_file():
                dst = output / "assets" / Path(name).name
                if not dst.exists():
                    shutil.copy2(src, dst)
        packages.append(listing)

    index = {
        "generator": "cubicrouter",
        "manifest": manifest["name"],
        "disclaimer": manifest["disclaimer"],
        "packages": packages,
    }
    (output / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return index
