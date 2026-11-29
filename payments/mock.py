"""免金鑰的 mock provider：本機展示、TDD、離線驗收都走這裡。"""

from __future__ import annotations

import hashlib
import json
from typing import Mapping

from payments.errors import WebhookError
from payments.models import CheckoutSession, PaymentStatus, WebhookEvent


class MockProvider:
    name = "mock"
    mode = "test"
    is_live = False

    def create_checkout(
        self,
        *,
        amount: float,
        currency: str,
        item: str,
        creator: str,
        mode: str = "test",
    ) -> CheckoutSession:
        seed = json.dumps(
            [amount, currency, item, creator], ensure_ascii=False, sort_keys=True
        ).encode("utf-8")
        session_id = "mock_" + hashlib.sha256(seed).hexdigest()[:16]
        return CheckoutSession(
            id=session_id,
            provider=self.name,
            mode=self.mode,
            amount=amount,
            currency=currency,
            item=item,
            creator=creator,
            checkout_url=f"mock://checkout/{session_id}",
            status=PaymentStatus.PENDING,
            raw={"note": "mock provider 不產生真實付款連結"},
        )

    def verify_webhook(
        self, payload: bytes, headers: Mapping[str, str] | None = None
    ) -> WebhookEvent:
        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WebhookError("mock webhook 不是合法 JSON") from exc
        if not isinstance(data, dict) or not data.get("session_id"):
            raise WebhookError("mock webhook 缺少 session_id")
        return WebhookEvent(
            id=data.get("id", data["session_id"]),
            session_id=str(data["session_id"]),
            status=PaymentStatus.parse(str(data.get("status", "pending"))),
            raw=data,
        )
