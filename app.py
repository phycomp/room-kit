"""room-kit Streamlit：模組庫 / cubicrouter / 展示服務 / 驗證。

本機自用，不呼叫外部付費 API，不處理金流。
"""

from __future__ import annotations

import io
import json
import tempfile
import zipfile
from pathlib import Path

import streamlit as st

from cubicrouter.channels import CHANNELS
from cubicrouter.listing_router import build_packages, load_manifest
from cubicrouter.showcase import build_showcase

DEFAULT_ASSETS = Path.home() / "3d-deliverables" / "output"
MANIFEST_NAME = "modular-home-kit.manifest.json"


def temp_dir() -> Path:
    base = Path("/tmp/opencode")
    return Path(
        tempfile.mkdtemp(
            prefix="room-kit-", dir=str(base) if base.is_dir() else None
        )
    )


def zip_dir(root: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(root))
    return buf.getvalue()


st.set_page_config(page_title="room-kit × cubicrouter", page_icon="🧊", layout="wide")
st.title("🧊 room-kit × cubicrouter")
st.caption("模組化 3D 套件 ｜ 多通路上架包 ｜ 創客展示服務 ｜ 本機驗證")

assets_text = st.sidebar.text_input("assets 目錄", str(DEFAULT_ASSETS))
assets_dir = Path(assets_text).expanduser()
manifest_path = assets_dir / MANIFEST_NAME

if not manifest_path.is_file():
    st.error(f"找不到 manifest：{manifest_path}")
    st.stop()

manifest = load_manifest(manifest_path)

tab1, tab2, tab3, tab4 = st.tabs(
    ["📦 模組庫", "🧭 cubicrouter", "🖼 展示服務", "✅ 驗證"]
)

# ---------------- 模組庫 ----------------
with tab1:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("模組數", manifest["module_count"])
    c2.metric("頂點", manifest.get("total_vertices", 0))
    c3.metric("模組庫實例", manifest.get("library_instances", 0))
    c4.metric("樣品實例", manifest.get("sample_instances", 0))

    categories = sorted({m.get("category", "other") for m in manifest["modules"]})
    chosen = st.selectbox("分類篩選", ["全部"] + categories)
    rows = [
        {
            "key": m["key"],
            "名稱": m.get("label", m["key"]),
            "分類": m.get("category", "other"),
            "尺寸 (m)": " × ".join(str(v) for v in m.get("size_m", [])),
            "頂點": m.get("prototype_vertices", 0),
        }
        for m in manifest["modules"]
        if chosen == "全部" or m.get("category", "other") == chosen
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)

    st.subheader("算圖預覽")
    views = [v for v in manifest.get("views", []) if (assets_dir / v).is_file()]
    if views:
        cols = st.columns(min(3, len(views)))
        for i, view in enumerate(views):
            cols[i % len(cols)].image(
                str(assets_dir / view), caption=Path(view).stem, use_container_width=True
            )
    else:
        st.warning("manifest 中的預覽圖不存在")
    st.info(manifest["disclaimer"])

# ---------------- cubicrouter ----------------
with tab2:
    st.subheader("通路路由")
    st.caption(
        "由單一 manifest 產生多通路「可直接貼上」上架包；"
        "不自動上傳、不串接金流。列印通路缺 STL/3MF 會標 needs_derivative。"
    )
    defaults = [k for k in ("fab", "cults3d", "pixup", "gumroad") if k in CHANNELS]
    selected = st.multiselect(
        "通路", list(CHANNELS), default=defaults, format_func=lambda k: CHANNELS[k].name
    )
    if st.button("產生上架包", type="primary") and selected:
        out = temp_dir() / "packages"
        index = build_packages(manifest_path, assets_dir, out, channels=selected)
        st.success(f"已產生 {len(index['packages'])} 份上架包：{out}")
        st.download_button(
            "下載 cubicrouter-packages.zip",
            data=zip_dir(out),
            file_name="cubicrouter-packages.zip",
            mime="application/zip",
        )
        st.json(index)
        for pkg in index["packages"]:
            with st.expander(f"{pkg['channel_name']}（{pkg['status']}）"):
                md_path = out / "packages" / pkg["channel"] / "listing.md"
                st.code(md_path.read_text(encoding="utf-8"), language="markdown")
    elif not selected:
        st.warning("請至少選一個通路")

# ---------------- 展示服務 ----------------
with tab3:
    st.subheader("替創客做展示頁")
    st.caption("輸入創客與作品名稱，產生可交付的靜態 HTML 與 model-card。")
    creator = st.text_input("創客／工作室", "在地創客工作站")
    title = st.text_input("作品標題", "三件共創樣品")
    if st.button("產生展示頁", type="primary"):
        out = temp_dir() / "showcase"
        result = build_showcase(
            manifest_path, assets_dir, out, creator=creator, title=title
        )
        html_path = Path(result["html"])
        card_path = Path(result["card"])
        st.success(f"展示頁已產生：{html_path}")
        st.download_button(
            "下載 index.html",
            data=html_path.read_bytes(),
            file_name="showcase-index.html",
            mime="text/html",
        )
        st.download_button(
            "下載 model-card.md",
            data=card_path.read_bytes(),
            file_name="model-card.md",
            mime="text/markdown",
        )
        st.components.v1.html(html_path.read_text(encoding="utf-8"), height=560, scrolling=True)

# ---------------- 驗證 ----------------
with tab4:
    st.subheader("交付驗證")
    report_path = assets_dir / "modular-home-verify-report.json"
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        st.success(f"verdict：{report.get('verdict')}")
        st.json(report)
    else:
        st.warning("尚無 verify report")
    st.code(
        "python3 verify.py " + str(assets_dir) + "\n"
        "python3 -m unittest discover -s tests -v",
        language="bash",
    )
    st.dataframe(
        [
            {"檔案": f["name"], "bytes": f["bytes"], "sha256": f["sha256"][:16] + "…"}
            for f in manifest.get("files", [])
        ],
        use_container_width=True,
        hide_index=True,
    )
