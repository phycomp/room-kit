"""Provider 選擇：由環境變數 PAYMENT_PROVIDER 決定，預設 mock。"""

from __future__ import annotations

import os
from typing import Protocol

from payments.errors import ConfigError
from payments.mock import MockProvider
from payments.models import CheckoutSession, WebhookEvent
from payments.stripe_provider import StripeProvider


class PaymentProvider(Protocol):
    name: str
    mode: str
    is_live: bool

    def create_checkout(
        self,
        *,
        amount: float,
        currency: str,
        item: str,
        creator: str,
        mode: str = "test",
    ) -> CheckoutSession: ...

    def verify_webhook(
        self, payload: bytes, headers: dict[str, str] | None = None
    ) -> WebhookEvent: ...


def get_provider(name: str | None = None) -> PaymentProvider:
    selected = (name or os.environ.get("PAYMENT_PROVIDER") or "mock").strip().lower()
    if selected == "mock":
        return MockProvider()
    if selected == "stripe":
        return StripeProvider()
    raise ConfigError(f"不支援的 PAYMENT_PROVIDER：{selected}")
