"""通路定義。費率為研究筆記的公開資訊摘錄，上架前須重查官方頁。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Channel:
    key: str
    name: str
    market: str  # game / print / local / store / source
    formats: tuple[str, ...]
    payout: str
    note: str
    price_range_usd: tuple[float, float]
    upload_api: bool = False  # 本 router 一律只產包，不自動上傳


CHANNELS: dict[str, Channel] = {
    "fab": Channel(
        key="fab",
        name="Fab (Epic)",
        market="game",
        formats=(".glb", ".fbx"),
        payout="88%",
        note="即時渲染／UE 生態；費率最高，但 discovery 仍在成熟中；AI 模型需標示。",
        price_range_usd=(12.0, 39.0),
    ),
    "cgtrader": Channel(
        key="cgtrader",
        name="CGTrader",
        market="game",
        formats=(".glb", ".fbx", ".obj"),
        payout="55–80%",
        note="非獨佔、可接客製案；KYC，首次撥款 ≥20 天；2026-09 改級距。",
        price_range_usd=(15.0, 59.0),
    ),
    "cults3d": Channel(
        key="cults3d",
        name="Cults3D",
        market="print",
        formats=(".stl", ".3mf", ".obj"),
        payout="約 80%",
        note="列印社群大；需可列印 STL/3MF，預覽多為圖片；AI 模型預設隱藏。",
        price_range_usd=(5.0, 25.0),
    ),
    "thangs": Channel(
        key="thangs",
        name="Thangs",
        market="print",
        formats=(".stl", ".3mf", ".obj"),
        payout="單件 70–85%／會員 14%",
        note="變現最彈性：單件、會員、Print Store 實體；Bundle 50% 分給設計師。",
        price_range_usd=(5.0, 29.0),
    ),
    "printables": Channel(
        key="printables",
        name="Printables (Prusa)",
        market="print",
        formats=(".stl", ".3mf"),
        payout="付費檔 80%／Clubs 10%",
        note="可直接開進 PrusaSlicer；Makes 實拍利於口碑；免費檔為主。",
        price_range_usd=(3.0, 19.0),
    ),
    "pixup": Channel(
        key="pixup",
        name="Phrozen PIXUP",
        market="local",
        formats=(".stl", ".3mf", ".glb"),
        payout="依平台條款",
        note="中文在地模型圖庫，適合台灣設計師與中文金流客服；條款須洽談確認。",
        price_range_usd=(5.0, 29.0),
    ),
    "gumroad": Channel(
        key="gumroad",
        name="Gumroad",
        market="store",
        formats=(".glb", ".blend", ".zip"),
        payout="約 90%",
        note="自有商店，客戶名單自有；無市集 discovery，流量要自己帶。",
        price_range_usd=(9.0, 49.0),
    ),
    "github": Channel(
        key="github",
        name="GitHub Release",
        market="source",
        formats=(".glb", ".blend", ".zip"),
        payout="0%（引流用）",
        note="開源工具鏈與範例，換取信任與 inbound 名單；核心模組免費。",
        price_range_usd=(0.0, 0.0),
    ),
}

DEFAULT_CHANNELS = tuple(CHANNELS)
