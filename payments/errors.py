"""金流錯誤型別。錯誤訊息永不包含金鑰。"""

from __future__ import annotations


class PaymentError(Exception):
    """金流層基底錯誤。"""


class ConfigError(PaymentError):
    """設定錯誤：缺少環境變數、不支援的 provider、模式不合規。"""


class ProviderError(PaymentError):
    """金流業者回傳錯誤。"""


class WebhookError(PaymentError):
    """webhook 簽章或內容驗證失敗。"""
