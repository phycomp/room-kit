"""cubicrouter 金流層：provider 抽象、費率試算、訂單與 webhook。

預設 provider 為 mock，不需任何金鑰；真實 provider 只從環境變數讀取金鑰。
"""

from payments.errors import ConfigError, PaymentError, ProviderError, WebhookError
from payments.fees import quote_fee
from payments.models import CheckoutSession, FeeQuote, Order, PaymentStatus, WebhookEvent
from payments.orders import JsonOrderStore, default_orders_path
from payments.provider import PaymentProvider, get_provider
from payments.service import PaymentService

__all__ = [
    "CheckoutSession",
    "ConfigError",
    "FeeQuote",
    "JsonOrderStore",
    "Order",
    "PaymentError",
    "PaymentProvider",
    "PaymentService",
    "PaymentStatus",
    "ProviderError",
    "WebhookError",
    "WebhookEvent",
    "default_orders_path",
    "get_provider",
    "quote_fee",
]
