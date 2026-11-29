"""PaymentService：串起 provider、訂單與 webhook 狀態。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Mapping

from payments.errors import PaymentError
from payments.models import Order, PaymentStatus
from payments.orders import JsonOrderStore
from payments.provider import PaymentProvider, get_provider


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class PaymentService:
    def __init__(
        self, provider: PaymentProvider | None = None, store: JsonOrderStore | None = None
    ) -> None:
        self.provider = provider or get_provider()
        self.store = store or JsonOrderStore()

    def create_order(
        self,
        *,
        amount: float,
        item: str,
        creator: str,
        currency: str = "usd",
    ) -> Order:
        session = self.provider.create_checkout(
            amount=amount, currency=currency, item=item, creator=creator
        )
        now = _utcnow()
        return self.store.upsert(
            Order(
                session_id=session.id,
                provider=session.provider,
                mode=session.mode,
                amount=amount,
                currency=currency.lower(),
                item=item,
                creator=creator,
                checkout_url=session.checkout_url,
                status=PaymentStatus.PENDING,
                created_at=now,
                updated_at=now,
            )
        )

    def handle_webhook(
        self, payload: bytes, headers: Mapping[str, str] | None = None
    ) -> Order:
        event = self.provider.verify_webhook(payload, dict(headers or {}))
        order = self.store.get(event.session_id)
        if order is None:
            raise PaymentError(f"webhook 指向未知訂單：{event.session_id}")
        updated = replace(order, status=event.status, updated_at=_utcnow())
        return self.store.upsert(updated)

    def list_orders(self) -> list[Order]:
        return self.store.list()
