# 實作計畫：cubicrouter 金流串接（2026-11-30）

> 使用者明確授權串接金流（覆蓋先前「本次不串接金流」的限制）。
> 硬規則：repo 內不得出現任何金鑰；預設 `mock` provider；真實 provider 只從 env 讀取；預設 test mode。

## 決策（已定，不再問）

| 項目 | 決定 | 理由 |
|---|---|---|
| 落點 | `room-kit/payments/`，由 Streamlit 第 5 頁與 CLI 操作 | 展示服務是信任層，收款就在同一個 repo |
| Provider 抽象 | `PaymentProvider` Protocol | 可換台灣／跨境業者，不被單一家綁死 |
| 預設 provider | `mock` | 免金鑰即可完整跑通，便於測試與展示 |
| 真實 provider | `stripe`（REST via stdlib `urllib`） | 跨境費率 2.9%+$0.30、無年費；不 pip install |
| 在地 provider | 費率試算支援 `newebpay`（2.8% 含稅、零固定費），不實際串接 | 依分析：台灣小量首選；API 需合約，先做決策工具 |
| 模式 | `PAYMENT_MODE=test` 預設；live 需明確設定 | 防誤扣款 |
| 訂單儲存 | JSONL，`PAYMENT_ORDERS_PATH`，預設 `.payments/orders.jsonl` | 可審計、idempotent、gitignore |
| Webhook | HMAC-SHA256 簽章驗證 + timestamp tolerance | 防偽造通知 |

## 檔案

```
payments/
  __init__.py        # 公開 API
  errors.py          # PaymentError / ConfigError / ProviderError / WebhookError
  models.py          # CheckoutSession / Order / WebhookEvent / FeeQuote
  provider.py        # PaymentProvider Protocol + get_provider()
  mock.py            # MockProvider（決定性、免金鑰）
  stripe_provider.py # StripeProvider（urllib，Authorization: Bearer <env>）
  fees.py            # 藍新／Stripe 費率試算
  orders.py          # JsonOrderStore（append-only、idempotent）
  service.py         # PaymentService：create_checkout / handle_webhook / list_orders
  cli.py             # quote / checkout / orders / verify-webhook
tests/test_payments.py
app.py               # 新增第 5 頁「💳 金流」
README.md            # 文件與免責宣告更新
.gitignore           # .payments/
高科技/cubicrouter-金流串接.md
高科技/README.md
```

## TDD 步驟

### RED（先寫測試，`tests/test_payments.py`）

1. `test_mock_checkout_is_deterministic_and_has_url`
2. `test_mock_provider_needs_no_credentials`
3. `test_stripe_provider_raises_without_key`
4. `test_stripe_provider_uses_test_endpoint_by_default`（monkeypatch urllib，不發外部請求）
5. `test_webhook_signature_verification`／`test_webhook_rejects_bad_signature`
6. `test_order_store_is_idempotent`（同一 session id 不重複）
7. `test_service_paid_webhook_transitions_order`
8. `test_fee_quote_newebpay_vs_stripe`（$29 → 28.19 vs 27.64，四捨五入到分）
9. `test_no_secret_literals_in_source`（掃描 repo 原始碼不出現 sk_live_/sk_test_ 等真實格式）
10. `test_live_mode_requires_explicit_opt_in`

### GREEN

依序實作 `errors` → `models` → `fees` → `orders` → `mock` → `stripe_provider` → `provider` → `service` → `cli` → `app.py`。

### REFACTOR

- 移除重複的金額四捨五入邏輯。
- 確保 log/error 訊息不含 key。
- `python3 -m py_compile` 與 `python3 -m unittest discover -s tests -v` 全綠。

## 驗收指令

```bash
cd ~/room-kit
python3 -m unittest discover -s tests -v
python3 -m py_compile app.py cubicrouter/*.py payments/*.py
python3 -m payments.cli quote --amount 29 --currency usd
python3 -m payments.cli checkout --amount 29 --item "三件共創樣品" --creator "在地創客工作站"
python3 -m payments.cli orders
git diff --cached | rg -n -i 'sk_live_|sk_test_|api[_-]?key|token=|secret=' || echo NO_SECRETS
```

## 不做的邊界

- 不實際撥款、不開的平台帳號、不呼叫外部付費 API（本機側）。
- 不寫入任何金鑰到 repo、剖面、日誌；`.env` 已 gitignore，只從 process env 讀。
- 不處理發票／報稅；只做收款與訂單狀態。
- 不自動上架（cubicrouter 仍只產包）。
