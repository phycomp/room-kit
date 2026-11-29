"""手續費試算。

資料依據見 ~/高科技/3D渲染引擎與格式盈利分析.md（2026-11-30）。
費率依核准合約為準；這裡只做決策用估算，不產生帳務。
"""

from __future__ import annotations

from payments.errors import ConfigError
from payments.models import FeeQuote

# code -> (比例費率, 每筆固定費, 說明)
_RATES = {
    "newebpay": (0.028, 0.0, "藍新 NewebPay：2.8% 含稅，免設定費／年費"),
    "stripe": (0.029, 0.30, "Stripe：2.9% + $0.30（外卡另加 1.5%）"),
}


def quote_fee(
    provider: str,
    amount: float,
    currency: str = "usd",
    international: bool = False,
) -> FeeQuote:
    key = provider.lower()
    if key not in _RATES:
        raise ConfigError(f"不支援的 provider：{provider}")
    rate, fixed, detail = _RATES[key]
    if key == "stripe" and international:
        rate += 0.015
        detail += "；國際卡 +1.5%"
    fee = round(amount * rate + fixed, 2)
    return FeeQuote(
        provider=key,
        currency=currency.lower(),
        amount=round(amount, 2),
        fee=fee,
        net=round(amount - fee, 2),
        detail=detail,
    )
