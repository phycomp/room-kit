"""Append-only JSONL 訂單儲存。

同一 session_id 重複寫入時，讀取以最後一筆為準，因此 upsert 是 idempotent。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from payments.models import Order


def default_orders_path() -> Path:
    override = os.environ.get("PAYMENT_ORDERS_PATH")
    if override:
        return Path(override).expanduser()
    return Path.cwd() / ".payments" / "orders.jsonl"


class JsonOrderStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path is not None else default_orders_path()

    def upsert(self, order: Order) -> Order:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(order.to_json() + "\n")
        return order

    def list(self) -> list[Order]:
        if not self.path.is_file():
            return []
        latest: dict[str, Order] = {}
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                order = Order.from_dict(json.loads(line))
            except (ValueError, TypeError):
                continue
            latest[order.session_id] = order
        return list(latest.values())

    def get(self, session_id: str) -> Order | None:
        for order in self.list():
            if order.session_id == session_id:
                return order
        return None
