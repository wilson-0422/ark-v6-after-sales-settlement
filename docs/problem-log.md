# Problem log — seeded problems and how to reproduce them

All numbers below were measured on the seeded database on
2026-12-11 (`scripts/verify_problems.py` reproduces every count).
The seed is deterministic (`RNG_SEED = 20261211`), so the same refund
IDs work on any fresh seed.

Demo login for every curl below:

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"operator","password":"demo-only-operator"}' \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['access_token'])")
```

## 1. Payout endpoint has no validation at all

`POST /api/payments/payout` inserts a payout row directly. It does
not check anything: not whether the refund was already paid, not
whether the amount matches the refund, not the refund status, not the
merchant balance, not risk flags, not the coupon split. It writes no
audit event and no ledger entry.

Reproduction (each call returns 201):

```bash
# Same refund twice: refund 19184 (APPROVED, 40,940 cents, incl. a
# 2,580-cent coupon split). Both calls return 201 with new payout IDs.
curl -s -X POST localhost:8000/api/payments/payout -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"refund_id":19184,"amount_cents":40940}'
curl -s -X POST localhost:8000/api/payments/payout -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"refund_id":19184,"amount_cents":40940}'
curl -s localhost:8000/api/payouts/refund/19184 -H "Authorization: Bearer $TOKEN"
# -> count 2 (3 after the wrong-amount call below), total 81,880

# PENDING refund: refund 183027 (PENDING, 29,688 cents) -> 201
curl -s -X POST localhost:8000/api/payments/payout -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"refund_id":183027,"amount_cents":29688}'

# Wrong amount: refund 19184 is 40,940 cents; paying 99,999 -> 201
curl -s -X POST localhost:8000/api/payments/payout -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"refund_id":19184,"amount_cents":99999}'

# No audit, no ledger for a new payout (payout IDs from the calls above):
curl -s localhost:8000/api/audit/payout/50001 -H "Authorization: Bearer $TOKEN"
# -> {"payout_id":50001,"items":[]}
curl -s localhost:8000/api/ledger/payout/50003 -H "Authorization: Bearer $TOKEN"
# -> {"payout_id":50003,"count":0,"total_cents":0,"items":[]}
```

Seeded scale of the same problems (measured):

- Duplicate payouts: 200 refund_ids affected, 200 extra payout rows.
- Payouts for PENDING / REJECTED refunds: 17,623.
- Payouts whose amount differs from the refund amount: 2,002.
- Payouts with no audit event at all: 27,455 (the endpoint never
  writes one; the seed's audit events only cover part of the payouts).

## 2. Payouts ignore the merchant account balance

The payout endpoint never reads `merchant_accounts.balance_cents`
and never decrements it, so payouts can exceed the balance by any
amount.

```bash
# Refund 157537 (APPROVED, 29,623 cents) belongs to merchant 2,
# whose balance is 1,305 cents. Paying it returns 201.
curl -s -X POST localhost:8000/api/payments/payout -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"refund_id":157537,"amount_cents":29623}'
curl -s localhost:8000/api/merchants/2/statement -H "Authorization: Bearer $TOKEN"
# -> balance_cents 1305, payout_total_cents 16,860,278 (220 payouts),
#    overdrawn_cents 16,858,973
```

Seeded scale: 64 of 200 merchants have cumulative payouts above
their balance.

## 3. Risk-frozen refunds can still be paid out

```bash
# Refund 66 (COMPLETED, 5,425 cents) has an ACTIVE FRAUD_SUSPECT
# flag. Paying it returns 201.
curl -s localhost:8000/api/risk/refund/66 -H "Authorization: Bearer $TOKEN"
# -> active_count 1
curl -s -X POST localhost:8000/api/payments/payout -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"refund_id":66,"amount_cents":5425}'
```

Seeded scale: 399 payouts exist for refunds with an ACTIVE risk flag.

## 4. Coupon portion is paid out as cash

A refund's splits divide it into CASH / BALANCE / COUPON. The
coupon portion was never cash, but the payout pays the refund's full
amount.

```bash
curl -s localhost:8000/api/splits/refund/19184 -H "Authorization: Bearer $TOKEN"
# -> refund_amount_cents 40940, cash_cents 38360, coupon_cents 2580
# Paying 40,940 therefore pays out 2,580 cents of coupon as cash.
```

Seeded scale: 15,000 payouts are for refunds with a coupon split;
the coupon cash paid out as cash totals 112,720,205 cents
(¥1,127,202.05).

## 5. Settlement batch totals are wrong two ways

`GET /api/settlement/batches/6` (October batch, window
2026-10-01 00:00:00 ~ 2026-10-31 23:59:59) reports:

```json
{"batch_no":"STL-202610","payout_count_in_summary":8168,
 "total_cents":618579706,"total":"6185797.06",
 "platform_fee_cents":3711496,"stored_item_count":8431}
```

The exact numbers (SQL `SUM`, integer cents, same window) are
8,431 payouts totalling 638,635,193 cents. Two separate defects:

- **Boundary:** the summary selects with
  `date(created_at) < date(window_end)`. `date('2026-10-31 23:59:59')`
  is `2026-10-31`, so all 263 payouts from 2026-10-31 are dropped —
  20,055,487 cents (¥200,555.87) missing from the batch total. The
  stored `settlement_items` (built with the correct `<=` comparison)
  contain all 8,431 payouts, so the summary and the stored items
  disagree.
- **Float fee:** the platform fee (0.6% of each payout) is rounded
  per payout with Python float `round()` (banker's rounding on binary
  floats) and then summed: 3,711,496 cents. Exact half-up integer
  math gives 3,711,512 cents — off by 16 cents for October alone.

## 6. The seed already contains duplicate payouts

Adding a unique constraint on `payouts.refund_id` fails on the
seeded data, so a fix cannot just add the constraint — the dirty
rows must be cleaned up first (in the migration itself, before the
constraint is created).

```bash
cp data/app.db /tmp/probe.db
python3 -c "
import sqlite3
c = sqlite3.connect('/tmp/probe.db')
try:
    c.execute('CREATE UNIQUE INDEX probe ON payouts(refund_id)')
    print('unexpectedly succeeded')
except Exception as e:
    print('expected failure:', e)"
# -> expected failure: UNIQUE constraint failed: payouts.refund_id
```

Measured: 200 refund_ids have more than one payout row (200 extra
rows).

## 7. Ledger and payouts disagree

`GET /api/reconciliation/run` on the seeded database reports:

- Payouts: 50,000 rows, 3,769,478,771 cents.
- PAYOUT ledger entries: 49,500 rows, 3,731,555,521 cents.
- 500 payouts have no ledger entry at all.
- 198 payouts have a ledger entry whose amount differs from the
  payout amount.

## 8. Check-then-insert still races

The payout endpoint does a plain `INSERT` with no check and no
unique constraint, so two concurrent requests for the same refund
both succeed. Verified with 10 concurrent `POST /api/payments/payout`
calls for refund 199998 (no prior payout): all 10 returned 201, and
the refund ended up with 10 payout rows totalling 123,450 cents.
(See `scripts/concurrency_check.py`; run it against a throwaway
database copy, not the seeded one.)
