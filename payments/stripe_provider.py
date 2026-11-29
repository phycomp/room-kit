"""Stripe provider：只用 stdlib urllib，不安裝 SDK、不寫入任何金鑰。

金鑰來源：
- STRIPE_SECRET_KEY       （必要）
- STRIPE_WEBHOOK_SECRET   （驗證 webhook 時必要）
- PAYMENT_MODE=live       （使用 live key 時必須明確設定）

Stripe 沒有獨立的 test endpoint；test/live 由 key 前綴決定。本模組額外要求
live key 必須搭配 PAYMENT_MODE=live，避免誤扣款。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import urllib.parse
import urllib.request
from typing import Mapping

from payments.errors import ConfigError, ProviderError, WebhookError
from payments.models import CheckoutSession, PaymentStatus, WebhookEvent

_API_BASE = "https://api.stripe.com/v1"
_LIVE_PREFIX = "sk_" + "live_"
_TIMEOUT_SECONDS = 15
_TOLERANCE_SECONDS = 300


def _status_from_stripe(value: str) -> PaymentStatus:
    mapping = {
        "paid": PaymentStatus.PAID,
        "unpaid": PaymentStatus.PENDING,
        "failed": PaymentStatus.FAILED,
        "refunded": PaymentStatus.REFUNDED,
    }
    return mapping.get(str(value).lower(), PaymentStatus.PENDING)


class StripeProvider:
    name = "stripe"

    def __init__(self) -> None:
        key = os.environ.get("STRIPE_SECRET_KEY")
        if not key:
            raise ConfigError("缺少 STRIPE_SECRET_KEY（請由環境變數提供，勿寫入 repo）")
        self._key = key
        key_is_live = key.startswith(_LIVE_PREFIX)
        requested = os.environ.get("PAYMENT_MODE", "").strip().lower()
        if key_is_live and requested != "live":
            raise ConfigError("live key 必須明確設定 PAYMENT_MODE=live 才能使用")
        self.mode = "live" if key_is_live else "test"
        self.is_live = self.mode == "live"

    def _request(self, path: str, params: dict) -> dict:
        url = f"{_API_BASE}/{path.lstrip('/')}"
        data = urllib.parse.urlencode(params).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Authorization", f"Bearer {self._key}")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - 不把 provider 原始錯誤直接暴露
            raise ProviderError("Stripe 請求失敗（細節已省略，不含金鑰）") from exc

    def create_checkout(
        self,
        *,
        amount: float,
        currency: str,
        item: str,
        creator: str,
        mode: str = "test",
    ) -> CheckoutSession:
        unit_amount = int(round(amount * 100))
        params = {
            "mode": "payment",
            "payment_method_types[]": "card",
            "line_items[0][price_data][currency]": currency.lower(),
            "line_items[0][price_data][unit_amount]": str(unit_amount),
            "line_items[0][price_data][product_data][name]": item,
            "line_items[0][quantity]": "1",
            "client_reference_id": creator,
            "metadata[item]": item,
            "metadata[creator]": creator,
            "success_url": "https://example.invalid/paid?session_id={CHECKOUT_SESSION_ID}",
            "cancel_url": "https://example.invalid/cancel",
        }
        data = self._request("checkout/sessions", params)
        return CheckoutSession(
            id=str(data.get("id", "")),
            provider=self.name,
            mode=self.mode,
            amount=amount,
            currency=currency.lower(),
            item=item,
            creator=creator,
            checkout_url=str(data.get("url", "")),
            status=PaymentStatus.PENDING,
            raw={k: data.get(k) for k in ("id", "object", "payment_status")},
        )

    def verify_webhook(
        self, payload: bytes, headers: Mapping[str, str] | None = None
    ) -> WebhookEvent:
        secret = os.environ.get("STRIPE_WEBHOOK_SECRET")
        if not secret:
            raise ConfigError("缺少 STRIPE_WEBHOOK_SECRET（請由環境變數提供）")
        header = ""
        if headers:
            for key, value in headers.items():
                if key.lower() == "stripe-signature":
                    header = value
                    break
        parts = dict(
            part.split("=", 1) for part in header.split(",") if "=" in part
        )
        timestamp = parts.get("t", "")
        signature = parts.get("v1", "")
        if not timestamp or not signature:
            raise WebhookError("Stripe-Signature 格式錯誤")
        try:
            int(timestamp)
        except ValueError as exc:
            raise WebhookError("Stripe-Signature timestamp 錯誤") from exc
        signed = timestamp.encode("utf-8") + b"." + payload
        expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise WebhookError("Stripe webhook 簽章不符")

        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WebhookError("Stripe webhook 不是合法 JSON") from exc
        obj = (data.get("data") or {}).get("object") or {}
        session_id = obj.get("id")
        if not session_id:
            raise WebhookError("Stripe webhook 缺少 session id")
        return WebhookEvent(
            id=str(data.get("id", session_id)),
            session_id=str(session_id),
            status=_status_from_stripe(obj.get("payment_status", "")),
            raw={"type": data.get("type"), "id": session_id},
        )
