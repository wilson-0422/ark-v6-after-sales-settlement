# Schema

SQLite, file `data/app.db` (gitignored, created by `scripts/migrate.py` /
`scripts/seed.py`). All data is fake.

## Tables

| Table | Columns | Notes |
|---|---|---|
| `operators` | id, username (unique), role, created_at | demo operator only |
| `merchant_accounts` | id, merchant_no (unique), name, balance_cents, status, created_at | 200 merchants; 20 seeded with a tiny balance |
| `orders` | id, order_no (unique), merchant_id → merchant_accounts, customer_name, total_cents, status, created_at | 600,000 rows |
| `refunds` | id, refund_no (unique), order_id → orders, merchant_id, status, amount_cents, reason, created_at, updated_at | 200,000 rows; PENDING 25 / APPROVED 35 / REJECTED 10 / COMPLETED 30 |
| `refund_splits` | id, refund_id → refunds, kind (CASH / BALANCE / COUPON), amount_cents, created_at | splits sum to the refund amount |
| `logistics` | id, order_id → orders, carrier, tracking_no, status, created_at | 2 rows per order |
| `payments` | id, order_id → orders, amount_cents, method, status, created_at | 1 row per order |
| `payouts` | id, refund_id → refunds, merchant_id, amount_cents, status, batch_id → settlement_batches, created_at | 50,000 rows; NO unique constraint on refund_id (deliberate) |
| `ledger_entries` | id, payout_id → payouts, refund_id → refunds, merchant_id, kind (PAYOUT / PAYMENT / FEE), direction (IN / OUT), amount_cents, created_at | 800,000 rows |
| `settlement_batches` | id, batch_no (unique), window_start, window_end, status, created_at | 6 monthly batches, May..Oct 2026 |
| `settlement_items` | id, batch_id → settlement_batches, payout_id → payouts, amount_cents, created_at | 1 row per payout, by window |
| `risk_flags` | id, refund_id → refunds, flag, status (ACTIVE / CLEARED), created_at | 5,000 rows |
| `tickets` | id, refund_id → refunds, type (REVIEW / APPEAL / FREEZE), status, assignee, created_at, updated_at | 20,000 rows |
| `audit_events` | id, refund_id, order_id, payout_id, actor, action, note, created_at | append-only log, 100,000 rows |

Refund `status` values: `PENDING`, `APPROVED`, `REJECTED`, `COMPLETED`.
Dates spread over 2026-05-01 … 2026-10-31. Amounts 500 … 150,000 cents.

## Migrations

`migrations/001_initial_schema.sql` creates everything above. A fix must
add new files (`002_*.sql`, …) — never edit `001` in place. Apply with:

```bash
python3 scripts/migrate.py
```
