"""金流資料模型：不可變 dataclass，便於測試與審計。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum


class PaymentStatus(str, Enum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"

    @classmethod
    def parse(cls, value: str) -> "PaymentStatus":
        try:
            return cls(str(value).lower())
        except ValueError:
            return cls.PENDING


@dataclass(frozen=True)
class FeeQuote:
    provider: str
    currency: str
    amount: float
    fee: float
    net: float
    detail: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class CheckoutSession:
    id: str
    provider: str
    mode: str
    amount: float
    currency: str
    item: str
    creator: str
    checkout_url: str
    status: PaymentStatus = PaymentStatus.PENDING
    raw: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["status"] = self.status.value
        return data


@dataclass(frozen=True)
class WebhookEvent:
    id: str
    session_id: str
    status: PaymentStatus
    raw: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Order:
    session_id: str
    provider: str
    mode: str
    amount: float
    currency: str
    item: str
    creator: str
    checkout_url: str
    status: PaymentStatus
    created_at: str
    updated_at: str

    def to_dict(self) -> dict:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_dict(cls, data: dict) -> "Order":
        payload = dict(data)
        payload["status"] = PaymentStatus.parse(payload.get("status", "pending"))
        allowed = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in payload.items() if k in allowed})
