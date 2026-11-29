"""room-kit Streamlit：模組庫 / cubicrouter / 展示服務 / 驗證 / 金流。

本機預設使用 mock provider，不呼叫外部付費 API；
切換真實 provider 時金鑰只從環境變數讀取，repo 內不存放任何金鑰。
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
from payments.errors import PaymentError
from payments.fees import quote_fee
from payments.provider import get_provider
from payments.service import PaymentService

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
st.caption("模組化 3D 套件 ｜ 多通路上架包 ｜ 創客展示服務 ｜ 本機驗證 ｜ 金流")

assets_text = st.sidebar.text_input("assets 目錄", str(DEFAULT_ASSETS))
assets_dir = Path(assets_text).expanduser()
manifest_path = assets_dir / MANIFEST_NAME

if not manifest_path.is_file():
    st.error(f"找不到 manifest：{manifest_path}")
    st.stop()

manifest = load_manifest(manifest_path)

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["📦 模組庫", "🧭 cubicrouter", "🖼 展示服務", "✅ 驗證", "💳 金流"]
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
        "不自動上傳。列印通路缺 STL/3MF 會標 needs_derivative。"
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

# ---------------- 金流 ----------------
with tab5:
    st.subheader("金流：費率試算與收款訂單")
    st.caption(
        "金鑰只從環境變數讀取，repo 內沒有任何金鑰；預設 mock provider 不扣款。"
        "費率為決策用估算，實際依業者核准合約。"
    )
    try:
        provider = get_provider()
        service = PaymentService(provider=provider)
        st.info(
            f"目前 provider：`{provider.name}` ｜ 模式：`{provider.mode}` ｜ "
            f"{'真實收款' if provider.is_live else '不會產生真實扣款'}"
        )
    except PaymentError as exc:
        st.error(str(exc))
        st.stop()

    st.markdown("#### 手續費試算")
    q_amount = st.number_input("金額", min_value=1.0, value=29.0, step=1.0)
    q_currency = st.selectbox("幣別", ["usd", "twd"])
    q_cols = st.columns(2)
    for col, name in zip(q_cols, ("stripe", "newebpay")):
        with col:
            quote = quote_fee(name, q_amount, q_currency)
            st.metric(f"{name} 實收", f"{q_currency.upper()} {quote.net:.2f}")
            st.caption(quote.detail)

    st.markdown("#### 建立訂單")
    p_amount = st.number_input("收款金額", min_value=1.0, value=29.0, step=1.0, key="pay_amount")
    p_item = st.text_input("商品", "三件共創樣品")
    p_creator = st.text_input("創客／工作室", "在地創客工作站")
    if st.button("建立收款訂單", type="primary"):
        try:
            order = service.create_order(
                amount=p_amount, item=p_item, creator=p_creator, currency=q_currency
            )
            st.success(f"訂單已建立：{order.session_id}（{order.checkout_url}）")
        except PaymentError as exc:
            st.error(str(exc))

    st.markdown("#### 本地訂單")
    orders = service.list_orders()
    if orders:
        st.dataframe(
            [
                {
                    "session": o.session_id,
                    "provider": o.provider,
                    "模式": o.mode,
                    "金額": f"{o.currency.upper()} {o.amount:.2f}",
                    "狀態": o.status.value,
                    "商品": o.item,
                }
                for o in reversed(orders)
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("尚無訂單")

    with st.expander("Webhook 驗收（mock）"):
        st.caption("把下面 payload 存成 event.json，再用 CLI 驗證狀態更新。")
        st.code(
            "python3 -m payments.cli verify-webhook --payload-file event.json\n"
            "python3 -m payments.cli orders",
            language="bash",
        )
        if orders:
            st.code(
                json.dumps(
                    {"session_id": orders[-1].session_id, "status": "paid"},
                    ensure_ascii=False,
                ),
                language="json",
            )
