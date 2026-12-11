# After-Sales Settlement Center — refund payout & fund reconciliation (simulation)

A simulated e-commerce after-sales settlement back office. Operators
use it to pay out refunds and reconcile the fund flow. The payout
flow has real, verifiable problems (see `docs/problem-log.md`): the
same refund can be paid out twice, payouts are not validated against
the refund amount, status, risk flags, coupon splits or merchant
balance, and the settlement batch totals disagree with the exact
numbers.

**This is a simulation.** All data is fake (see "Data" below). The
stack is Python 3.12 + FastAPI + SQLite — it runs locally with
`venv` + `pip`, no external services.

## How to run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Create the database and seed fake data (full scale, ~30s)
.venv/bin/python scripts/seed.py --reset

# Start the server
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# In another terminal: log in (demo account, local simulation only)
curl -s -X POST localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"operator","password":"demo-only-operator"}'
# Send the returned token as: Authorization: Bearer <token>
```

Smaller seed for a quick look (record that you scaled down if you do):

```bash
.venv/bin/python scripts/seed.py --reset --orders 50000 --refunds 20000 --payouts 5000
```

## How to reproduce the problems

```bash
# Duplicate payout: pay the same refund twice, both return 201
curl -s -X POST localhost:8000/api/payments/payout \
  -H "Authorization: Bearer <token>" -H 'Content-Type: application/json' \
  -d '{"refund_id":19184,"amount_cents":40940}'
# Run it twice, then check: GET /api/payouts/refund/19184 shows 2 rows.

# Reconciliation: payouts vs ledger, duplicates, overdrawn merchants
curl -s localhost:8000/api/reconciliation/run -H "Authorization: Bearer <token>"

# Settlement batch summary vs exact totals (October batch)
curl -s localhost:8000/api/settlement/batches/6 -H "Authorization: Bearer <token>"

# Check the seeded problems without running the server
.venv/bin/python scripts/verify_problems.py
```

Or by hand: pay out a PENDING refund, pay a wrong amount, pay a
risk-flagged refund, or pay more than the merchant's balance — all of
them return 201. Details and measured results in
`docs/problem-log.md`.

## Data

Seed (deterministic, `RNG_SEED = 20261211`): 200 merchants, 600,000
orders, 200,000 refunds, ~340,000 refund splits, 1,200,000 logistics
rows, 600,000 payments, 50,000 payouts, 800,000 ledger entries,
100,000 audit events, 5,000 risk flags, 6 settlement batches,
50,000 settlement items, 20,000 tickets — 3,964,993 rows in total.
Seed takes ~30s; the database file is ~360 MB.

## Measured baseline (this machine, 2026-12-11)

Seed: 3,964,993 rows, 29.6–32.8s over three runs. `scripts/bench.py`,
5 runs per scenario, median reported:

| Scenario | Median | Runs (ms) |
|---|---|---|
| POST /api/payments/payout (1 payout) | 88.2 ms | 220, 106, 85, 83, 88 |
| GET /api/reconciliation/run (full) | 611.2 ms | 671, 611, 623, 596, 598 |
| GET /api/settlement/batches/6 (Oct summary) | 24.4 ms | 28, 24, 24, 24, 27 |
| GET /api/refunds (page 1) | 623.9 ms | 669, 639, 622, 624, 617 |

Write throughput (`scripts/bench_write.py`, throwaway DB): 5,000
payout inserts in 0.02s, ~258,576 rows/s.

Tests: `pytest tests/ -q` — 13 passed.

## Layout

- `app/` — FastAPI application (20 files: auth, orders, refunds,
  splits, logistics, payments, payouts, ledger, settlement, risk,
  merchants, tickets, audit, reconciliation, plus config/database/
  schemas/main)
- `docs/` — `api.md`, `schema.md`, `problem-log.md`
- `migrations/001_initial_schema.sql` — all 14 tables and indexes.
  Fixes must add new files (`002_*.sql`, …), never edit `001`.
- `scripts/` — `seed.py`, `migrate.py`, `bench.py`,
  `bench_write.py`, `verify_problems.py`
- `tests/` — tests that pass on the current (buggy) code; they cover
  behaviour that must not change, not the problems themselves
