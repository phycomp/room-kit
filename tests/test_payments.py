"""金流層測試：TDD RED → GREEN。

所有金鑰皆為測試用假值，且以字串串接方式產生，避免 repo 出現真實金鑰格式。
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from payments.errors import ConfigError, PaymentError, WebhookError
from payments.fees import quote_fee
from payments.mock import MockProvider
from payments.models import Order, PaymentStatus
from payments.orders import JsonOrderStore
from payments.service import PaymentService
from payments.stripe_provider import StripeProvider

DUMMY_TEST_KEY = "sk_" + "test_" + "dummykey0000000000000000"
DUMMY_LIVE_KEY = "sk_" + "live_" + "dummykey0000000000000000"
DUMMY_WEBHOOK_SECRET = "whsec_" + "dummysecret000000000000"


def make_webhook_payload(session_id: str, status: str = "paid") -> bytes:
    return json.dumps(
        {
            "type": "checkout.session.completed",
            "data": {
                "object": {"id": session_id, "payment_status": status}
            },
        }
    ).encode("utf-8")


def make_stripe_signature(payload: bytes, secret: str, ts: int = 1_700_000_000) -> str:
    signed = f"{ts}.".encode() + payload
    digest = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


class FeeTests(unittest.TestCase):
    def test_fee_quote_newebpay_vs_stripe(self):
        local = quote_fee("newebpay", 29.0, currency="twd")
        self.assertEqual(local.provider, "newebpay")
        self.assertEqual(local.fee, 0.81)
        self.assertEqual(local.net, 28.19)

        global_ = quote_fee("stripe", 29.0, currency="usd")
        self.assertEqual(global_.provider, "stripe")
        self.assertEqual(global_.fee, 1.14)
        self.assertEqual(global_.net, 27.86)

        intl = quote_fee("stripe", 29.0, currency="usd", international=True)
        self.assertEqual(intl.fee, 1.58)
        self.assertEqual(intl.net, 27.42)

    def test_unknown_provider_raises(self):
        with self.assertRaises(ConfigError):
            quote_fee("no-such-provider", 10.0)


class MockProviderTests(unittest.TestCase):
    def test_mock_provider_needs_no_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            provider = MockProvider()
        self.assertEqual(provider.name, "mock")

    def test_mock_checkout_is_deterministic_and_has_url(self):
        kwargs = dict(amount=29.0, currency="usd", item="樣品", creator="創客")
        first = MockProvider().create_checkout(**kwargs)
        second = MockProvider().create_checkout(**kwargs)
        self.assertEqual(first.id, second.id)
        self.assertTrue(first.checkout_url.startswith("mock://checkout/"))
        self.assertEqual(first.status, PaymentStatus.PENDING)

    def test_mock_webhook_transitions(self):
        provider = MockProvider()
        payload = json.dumps(
            {"session_id": "mock_abc", "status": "paid"}
        ).encode("utf-8")
        event = provider.verify_webhook(payload, {})
        self.assertEqual(event.session_id, "mock_abc")
        self.assertEqual(event.status, PaymentStatus.PAID)

    def test_mock_webhook_rejects_malformed(self):
        with self.assertRaises(WebhookError):
            MockProvider().verify_webhook(b"not-json", {})


class StripeProviderTests(unittest.TestCase):
    def test_stripe_provider_raises_without_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ConfigError):
                StripeProvider()

    def test_stripe_mode_defaults_to_test_from_key_prefix(self):
        with patch.dict(
            os.environ,
            {"STRIPE_SECRET_KEY": DUMMY_TEST_KEY, "PAYMENT_MODE": ""},
            clear=True,
        ):
            provider = StripeProvider()
        self.assertEqual(provider.mode, "test")
        self.assertFalse(provider.is_live)

    def test_live_mode_requires_explicit_opt_in(self):
        with patch.dict(
            os.environ, {"STRIPE_SECRET_KEY": DUMMY_LIVE_KEY}, clear=True
        ):
            with self.assertRaises(ConfigError):
                StripeProvider()

    def test_live_mode_allowed_with_explicit_flag(self):
        with patch.dict(
            os.environ,
            {"STRIPE_SECRET_KEY": DUMMY_LIVE_KEY, "PAYMENT_MODE": "live"},
            clear=True,
        ):
            provider = StripeProvider()
        self.assertTrue(provider.is_live)

    def test_stripe_checkout_posts_to_stripe_api(self):
        captured = {}

        class FakeResponse:
            def read(self):
                return json.dumps({"id": "cs_test_123", "url": "https://checkout.stripe.com/c/pay/cs_test_123"}).encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(request, timeout=None):
            captured["url"] = request.full_url
            captured["headers"] = dict(request.header_items())
            captured["data"] = request.data
            return FakeResponse()

        with patch.dict(
            os.environ,
            {"STRIPE_SECRET_KEY": DUMMY_TEST_KEY, "PAYMENT_MODE": "test"},
            clear=True,
        ), patch("payments.stripe_provider.urllib.request.urlopen", fake_urlopen):
            session = StripeProvider().create_checkout(
                amount=29.0, currency="usd", item="樣品", creator="創客"
            )

        self.assertTrue(captured["url"].startswith("https://api.stripe.com/v1/checkout/sessions"))
        self.assertEqual(session.id, "cs_test_123")
        auth = captured["headers"].get("Authorization", "")
        self.assertTrue(auth.startswith("Bearer sk_"))
        self.assertNotIn(auth, json.dumps(session.to_dict()))

    def test_webhook_signature_verification(self):
        payload = make_webhook_payload("cs_test_123")
        sig = make_stripe_signature(payload, DUMMY_WEBHOOK_SECRET)
        with patch.dict(
            os.environ,
            {
                "STRIPE_SECRET_KEY": DUMMY_TEST_KEY,
                "STRIPE_WEBHOOK_SECRET": DUMMY_WEBHOOK_SECRET,
            },
            clear=True,
        ):
            event = StripeProvider().verify_webhook(
                payload, {"Stripe-Signature": sig}
            )
        self.assertEqual(event.session_id, "cs_test_123")
        self.assertEqual(event.status, PaymentStatus.PAID)

    def test_webhook_rejects_bad_signature(self):
        payload = make_webhook_payload("cs_test_123")
        with patch.dict(
            os.environ,
            {
                "STRIPE_SECRET_KEY": DUMMY_TEST_KEY,
                "STRIPE_WEBHOOK_SECRET": DUMMY_WEBHOOK_SECRET,
            },
            clear=True,
        ):
            with self.assertRaises(WebhookError):
                StripeProvider().verify_webhook(
                    payload, {"Stripe-Signature": "t=1700000000,v1=deadbeef"}
                )


class OrderStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "orders.jsonl"
        self.store = JsonOrderStore(self.path)

    def make_order(self, session_id="s1", status=PaymentStatus.PENDING):
        return Order(
            session_id=session_id,
            provider="mock",
            mode="test",
            amount=29.0,
            currency="usd",
            item="樣品",
            creator="創客",
            checkout_url="mock://checkout/" + session_id,
            status=status,
            created_at="2026-11-30T00:00:00Z",
            updated_at="2026-11-30T00:00:00Z",
        )

    def test_order_store_is_idempotent(self):
        self.store.upsert(self.make_order())
        self.store.upsert(self.make_order(status=PaymentStatus.PAID))
        orders = self.store.list()
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0].status, PaymentStatus.PAID)

    def test_order_store_roundtrip(self):
        self.store.upsert(self.make_order("s2"))
        reloaded = JsonOrderStore(self.path).get("s2")
        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded.item, "樣品")


class PaymentServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = JsonOrderStore(Path(self.tmp.name) / "orders.jsonl")

    def test_service_paid_webhook_transitions_order(self):
        service = PaymentService(provider=MockProvider(), store=self.store)
        order = service.create_order(amount=29.0, item="樣品", creator="創客")
        self.assertEqual(order.status, PaymentStatus.PENDING)

        updated = service.handle_webhook(
            json.dumps({"session_id": order.session_id, "status": "paid"}).encode()
        )
        self.assertEqual(updated.status, PaymentStatus.PAID)
        self.assertEqual(service.list_orders()[0].status, PaymentStatus.PAID)

    def test_service_rejects_webhook_for_unknown_order(self):
        service = PaymentService(provider=MockProvider(), store=self.store)
        with self.assertRaises(PaymentError):
            service.handle_webhook(
                json.dumps({"session_id": "missing", "status": "paid"}).encode()
            )


class SecretHygieneTests(unittest.TestCase):
    def test_no_real_key_literals_in_repo_source(self):
        root = Path(__file__).resolve().parents[1]
        bad_patterns = (
            "sk_live_" + "a" * 20,
            "sk_test_" + "a" * 20,
            "ghp_" + "a" * 20,
            "whsec_" + "a" * 20,
        )
        for path in list(root.glob("*.py")) + list(root.glob("payments/*.py")):
            text = path.read_text(encoding="utf-8")
            for pattern in bad_patterns:
                self.assertNotIn(pattern, text, path.name)


if __name__ == "__main__":
    unittest.main()
