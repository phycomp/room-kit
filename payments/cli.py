"""金流 CLI：quote / checkout / orders / verify-webhook。

範例：
  python3 -m payments.cli quote --amount 29
  python3 -m payments.cli checkout --amount 29 --item "三件共創樣品" --creator "在地創客工作站"
  python3 -m payments.cli orders
  python3 -m payments.cli verify-webhook --payload-file event.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from payments.errors import PaymentError
from payments.fees import quote_fee
from payments.provider import get_provider
from payments.service import PaymentService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python3 -m payments.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    quote = sub.add_parser("quote", help="手續費與實收試算")
    quote.add_argument("--amount", type=float, required=True)
    quote.add_argument("--currency", default="usd")
    quote.add_argument("--provider", default="stripe", choices=["stripe", "newebpay"])
    quote.add_argument("--international", action="store_true")

    checkout = sub.add_parser("checkout", help="建立訂單（預設 mock，不扣款）")
    checkout.add_argument("--amount", type=float, required=True)
    checkout.add_argument("--currency", default="usd")
    checkout.add_argument("--item", required=True)
    checkout.add_argument("--creator", required=True)

    sub.add_parser("orders", help="列出本地訂單")

    webhook = sub.add_parser("verify-webhook", help="驗證 webhook 並更新訂單狀態")
    webhook.add_argument("--payload-file", required=True, type=Path)
    webhook.add_argument("--signature", default="")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "quote":
            result = quote_fee(
                args.provider, args.amount, args.currency, args.international
            )
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
            return 0

        service = PaymentService()
        if args.command == "checkout":
            order = service.create_order(
                amount=args.amount,
                currency=args.currency,
                item=args.item,
                creator=args.creator,
            )
            print(json.dumps(order.to_dict(), ensure_ascii=False, indent=2))
            return 0

        if args.command == "orders":
            orders = [order.to_dict() for order in service.list_orders()]
            print(json.dumps(orders, ensure_ascii=False, indent=2))
            return 0

        if args.command == "verify-webhook":
            payload = args.payload_file.read_bytes()
            headers = {"Stripe-Signature": args.signature} if args.signature else {}
            order = service.handle_webhook(payload, headers)
            print(json.dumps(order.to_dict(), ensure_ascii=False, indent=2))
            return 0
    except PaymentError as exc:
        print(f"金流錯誤：{exc}")
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
