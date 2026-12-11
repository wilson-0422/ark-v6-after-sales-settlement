"""Seed the settlement-center database with fake data.

Scale is roughly 2x the 53-period simulation:

    merchants           200
    orders              600,000
    refunds             200,000
    refund_splits       ~340,000
    logistics           1,200,000 (2 per order)
    payments            600,000 (1 per order)
    payouts             50,000 (incl. ~200 duplicate rows, see below)
    ledger_entries      800,000
    audit_events        100,000
    risk_flags          5,000
    settlement_batches  6 (one per month, May..Oct 2026)
    settlement_items    50,000 (one per payout)
    tickets             20,000

Seeded problems (deliberate — see docs/problem-log.md):

- ~200 duplicate payouts: 200 refunds have a second payout row.
- ~500 payouts have no ledger entry; ~200 have a ledger entry whose
  amount differs from the payout.
- Payouts exist for PENDING / REJECTED refunds and for refunds with an
  ACTIVE risk flag, because the payout endpoint never checked.
- Payouts pay the refund's full amount, including the coupon portion
  of the split (the coupon money was never cash).
- 20 merchants are seeded with a tiny balance, so their cumulative
  payouts exceed the balance by a wide margin.

Usage:
    python3 scripts/seed.py --reset
    python3 scripts/seed.py --reset --orders 50000 --refunds 20000

Speed: indexes are dropped before the bulk load and recreated after,
so a full seed finishes well inside 60 seconds.
"""
from __future__ import annotations

import argparse
import random
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DB_PATH  # noqa: E402
from scripts.migrate import apply as apply_migrations  # noqa: E402

RNG_SEED = 20261211
FIRST_DAY = "2026-05-01"
LAST_DAY = "2026-10-31"

REFUND_STATUSES = ["PENDING", "APPROVED", "REJECTED", "COMPLETED"]
REFUND_WEIGHTS = [25, 35, 10, 30]
ORDER_STATUSES = ["PAID", "SHIPPED", "COMPLETED", "CREATED", "REFUNDED"]
ORDER_WEIGHTS = [45, 25, 20, 5, 5]
ACTIONS = ["PAYOUT_CREATED", "REFUND_APPROVED", "REFUND_REJECTED", "TICKET_OPENED", "BATCH_CLOSED", "FLAG_RAISED"]
FLAGS = ["FRAUD_SUSPECT", "ABNORMAL_AMOUNT", "FREQUENT_REFUND", "NEW_DEVICE"]
TICKET_TYPES = ["REVIEW", "APPEAL", "FREEZE"]


def _days() -> list[str]:
    from datetime import date, timedelta

    start = date(2026, 5, 1)
    out = []
    d = start
    while d <= date(2026, 10, 31):
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


DAYS = _days()
MONTH_WINDOWS = [
    ("STL-202605", "2026-05-01 00:00:00", "2026-05-31 23:59:59"),
    ("STL-202606", "2026-06-01 00:00:00", "2026-06-30 23:59:59"),
    ("STL-202607", "2026-07-01 00:00:00", "2026-07-31 23:59:59"),
    ("STL-202608", "2026-08-01 00:00:00", "2026-08-31 23:59:59"),
    ("STL-202609", "2026-09-01 00:00:00", "2026-09-30 23:59:59"),
    ("STL-202610", "2026-10-01 00:00:00", "2026-10-31 23:59:59"),
]


def _ts(rng: random.Random) -> str:
    day = DAYS[rng.randrange(len(DAYS))]
    return f"{day} {rng.randrange(24):02d}:{rng.randrange(60):02d}:{rng.randrange(60):02d}"


def _weighted(rng: random.Random, values: list[str], weights: list[int]) -> str:
    x = rng.randrange(100)
    acc = 0
    for value, w in zip(values, weights):
        acc += w
        if x < acc:
            return value
    return values[-1]


def seed(db_path: Path, n_orders: int, n_refunds: int, scale_payouts: int) -> dict[str, int]:
    rng = random.Random(RNG_SEED)
    randint = rng.randint
    randrange = rng.randrange
    counts: dict[str, int] = {}

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=MEMORY")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA cache_size=-131072")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA foreign_keys=OFF")

    # Drop indexes for the bulk load; recreate them afterwards.
    indexes = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL"
    ).fetchall()
    for name, _ in indexes:
        conn.execute(f'DROP INDEX IF EXISTS "{name}"')
    conn.commit()

    def bulk(table_sql: str, rows, chunk: int = 20000) -> int:
        total = 0
        buf = []
        for row in rows:
            buf.append(row)
            if len(buf) >= chunk:
                conn.executemany(table_sql, buf)
                total += len(buf)
                buf.clear()
        if buf:
            conn.executemany(table_sql, buf)
            total += len(buf)
        conn.commit()
        return total

    # --- operators / merchants -------------------------------------------------
    conn.execute(
        "INSERT INTO operators (id, username, role, created_at) VALUES (1, 'operator', 'operator', '2026-05-01 00:00:00')"
    )
    merchants = []
    for i in range(1, 201):
        balance = randint(100, 5000) if i <= 20 else randint(5_000_000, 50_000_000)
        merchants.append((f"MCH-{i:04d}", f"Merchant {i}", balance, "ACTIVE", "2026-05-01 00:00:00"))
    counts["merchant_accounts"] = bulk(
        "INSERT INTO merchant_accounts (merchant_no, name, balance_cents, status, created_at) VALUES (?,?,?,?,?)",
        merchants,
    )

    # --- orders ------------------------------------------------------------------
    def order_rows():
        for i in range(1, n_orders + 1):
            merchant_id = ((i * 7919) % 200) + 1
            yield (
                f"ORD-{i:07d}",
                merchant_id,
                f"Customer {i:06d}",
                randint(500, 500_000),
                _weighted(rng, ORDER_STATUSES, ORDER_WEIGHTS),
                _ts(rng),
            )

    order_totals: list[int] = []
    # Re-generate totals deterministically is wasteful; capture them inline.
    # (We regenerate the same sequence for payments/ledger below by
    # storing totals as we go — orders are generated once here.)
    totals_buf: list[int] = []

    def order_rows_capture():
        for i in range(1, n_orders + 1):
            merchant_id = ((i * 7919) % 200) + 1
            total = randint(500, 500_000)
            totals_buf.append(total)
            yield (
                f"ORD-{i:07d}",
                merchant_id,
                f"Customer {i:06d}",
                total,
                _weighted(rng, ORDER_STATUSES, ORDER_WEIGHTS),
                _ts(rng),
            )

    counts["orders"] = bulk(
        "INSERT INTO orders (order_no, merchant_id, customer_name, total_cents, status, created_at)"
        " VALUES (?,?,?,?,?,?)",
        order_rows_capture(),
    )
    order_totals = totals_buf

    # --- refunds -----------------------------------------------------------------
    refund_amounts: list[int] = []
    refund_order_ids: list[int] = []
    refund_merchants: list[int] = []

    def refund_rows():
        for i in range(1, n_refunds + 1):
            order_id = randint(1, n_orders)
            amount = randint(500, 150_000)
            refund_amounts.append(amount)
            refund_order_ids.append(order_id)
            refund_merchants.append(((order_id * 7919) % 200) + 1)
            yield (
                f"RFD-{i:07d}",
                order_id,
                refund_merchants[-1],
                _weighted(rng, REFUND_STATUSES, REFUND_WEIGHTS),
                amount,
                "quality issue" if i % 3 else "changed mind",
                _ts(rng),
                _ts(rng),
            )

    counts["refunds"] = bulk(
        "INSERT INTO refunds (refund_no, order_id, merchant_id, status, amount_cents, reason, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        refund_rows(),
    )

    # --- refund splits -----------------------------------------------------------
    def split_rows():
        for rid, amount in enumerate(refund_amounts, start=1):
            x = rng.random()
            coupon = balance = 0
            if x < 0.30:
                coupon = randint(100, max(100, amount // 5))
            if rng.random() < 0.40:
                balance = randint(100, max(100, amount // 4))
            cash = amount - coupon - balance
            if cash < 100:
                cash, coupon, balance = amount, 0, 0
            ts = _ts(rng)
            yield (rid, "CASH", cash, ts)
            if balance:
                yield (rid, "BALANCE", balance, ts)
            if coupon:
                yield (rid, "COUPON", coupon, ts)

    counts["refund_splits"] = bulk(
        "INSERT INTO refund_splits (refund_id, kind, amount_cents, created_at) VALUES (?,?,?,?)",
        split_rows(),
    )

    # --- logistics (2 per order) ---------------------------------------------------
    def logistics_rows():
        for oid in range(1, n_orders + 1):
            ts = _ts(rng)
            yield (oid, "SF", f"SF{oid:09d}A", "DELIVERED", ts)
            yield (oid, "YTO", f"YT{oid:09d}B", "IN_TRANSIT", ts)

    counts["logistics"] = bulk(
        "INSERT INTO logistics (order_id, carrier, tracking_no, status, created_at) VALUES (?,?,?,?,?)",
        logistics_rows(),
    )

    # --- payments (1 per order) ------------------------------------------------------
    def payment_rows():
        for oid, total in enumerate(order_totals, start=1):
            yield (oid, total, "WECHAT" if oid % 2 else "ALIPAY", "PAID", _ts(rng))

    counts["payments"] = bulk(
        "INSERT INTO payments (order_id, amount_cents, method, status, created_at) VALUES (?,?,?,?,?)",
        payment_rows(),
    )

    # --- payouts ----------------------------------------------------------------------
    n_base = scale_payouts - 200
    payout_refund_ids = rng.sample(range(1, n_refunds + 1), n_base)
    dup_refund_ids = rng.sample(payout_refund_ids, 200)

    payout_rows: list[tuple] = []  # (refund_id, merchant_id, amount, created_at)
    for rid in payout_refund_ids:
        amount = refund_amounts[rid - 1]
        if rng.random() < 0.04:
            amount = max(100, amount + randint(-5000, 5000))
        payout_rows.append((rid, refund_merchants[rid - 1], amount, _ts(rng)))
    for rid in dup_refund_ids:
        amount = refund_amounts[rid - 1]
        payout_rows.append((rid, refund_merchants[rid - 1], amount, _ts(rng)))

    def payout_rows_gen():
        for rid, merchant_id, amount, ts in payout_rows:
            yield (rid, merchant_id, amount, "COMPLETED", None, ts)

    counts["payouts"] = bulk(
        "INSERT INTO payouts (refund_id, merchant_id, amount_cents, status, batch_id, created_at)"
        " VALUES (?,?,?,?,?,?)",
        payout_rows_gen(),
    )

    # --- settlement batches + items -----------------------------------------------------
    batch_ids = []
    for batch_no, start, end in MONTH_WINDOWS:
        cur = conn.execute(
            "INSERT INTO settlement_batches (batch_no, window_start, window_end, status, created_at)"
            " VALUES (?,?,?,?,?)",
            (batch_no, start, end, "CLOSED" if batch_no != "STL-202610" else "OPEN", "2026-05-01 00:00:00"),
        )
        batch_ids.append(cur.lastrowid)
    conn.commit()
    counts["settlement_batches"] = len(batch_ids)

    def batch_of(ts: str) -> int:
        month = int(ts[5:7])
        return batch_ids[month - 5]

    def item_rows():
        for pid, (_rid, _m, amount, ts) in enumerate(payout_rows, start=1):
            yield (batch_of(ts), pid, amount, ts)

    counts["settlement_items"] = bulk(
        "INSERT INTO settlement_items (batch_id, payout_id, amount_cents, created_at) VALUES (?,?,?,?)",
        item_rows(),
    )

    # --- ledger ---------------------------------------------------------------------------
    n_ledger_target = 800_000
    missing_payout_idx = set(rng.sample(range(len(payout_rows)), 500))
    wrong_payout_idx = set(rng.sample(range(len(payout_rows)), 200))

    def ledger_payout_rows():
        for idx, (rid, merchant_id, amount, ts) in enumerate(payout_rows):
            if idx in missing_payout_idx:
                continue
            entry_amount = amount
            if idx in wrong_payout_idx:
                entry_amount = max(100, amount + randint(-1000, 1000))
            yield (idx + 1, rid, merchant_id, "PAYOUT", "OUT", entry_amount, ts)

    n_payout_ledger = bulk(
        "INSERT INTO ledger_entries (payout_id, refund_id, merchant_id, kind, direction, amount_cents, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        ledger_payout_rows(),
    )

    def ledger_payment_rows():
        for oid, total in enumerate(order_totals, start=1):
            yield (None, None, ((oid * 7919) % 200) + 1, "PAYMENT", "IN", total, _ts(rng))

    n_payment_ledger = bulk(
        "INSERT INTO ledger_entries (payout_id, refund_id, merchant_id, kind, direction, amount_cents, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        ledger_payment_rows(),
    )

    n_fee = n_ledger_target - n_payout_ledger - n_payment_ledger

    def ledger_fee_rows():
        for _ in range(n_fee):
            yield (
                None,
                randint(1, n_refunds),
                randint(1, 200),
                "FEE",
                "OUT",
                randint(10, 500),
                _ts(rng),
            )

    n_fee_ledger = bulk(
        "INSERT INTO ledger_entries (payout_id, refund_id, merchant_id, kind, direction, amount_cents, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        ledger_fee_rows(),
    )
    counts["ledger_entries"] = n_payout_ledger + n_payment_ledger + n_fee_ledger

    # --- risk flags --------------------------------------------------------------------------
    payout_refund_set = set(payout_refund_ids)
    flag_on_payout = rng.sample(sorted(payout_refund_set), 500)
    flag_other = rng.sample(
        [r for r in range(1, n_refunds + 1) if r not in payout_refund_set], 4500
    )

    def risk_rows():
        for rid in flag_on_payout + flag_other:
            yield (
                rid,
                FLAGS[randrange(len(FLAGS))],
                "ACTIVE" if rng.random() < 0.8 else "CLEARED",
                _ts(rng),
            )

    counts["risk_flags"] = bulk(
        "INSERT INTO risk_flags (refund_id, flag, status, created_at) VALUES (?,?,?,?)",
        risk_rows(),
    )

    # --- tickets --------------------------------------------------------------------------------
    def ticket_rows():
        for _ in range(20_000):
            yield (
                randint(1, n_refunds),
                TICKET_TYPES[randrange(len(TICKET_TYPES))],
                _weighted(rng, ["OPEN", "IN_PROGRESS", "CLOSED"], [50, 30, 20]),
                f"agent-{randint(1, 20)}",
                _ts(rng),
                _ts(rng),
            )

    counts["tickets"] = bulk(
        "INSERT INTO tickets (refund_id, type, status, assignee, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?)",
        ticket_rows(),
    )

    # --- audit events -----------------------------------------------------------------------------
    def audit_rows():
        for _ in range(100_000):
            yield (
                randint(1, n_refunds),
                randint(1, n_orders),
                randint(1, scale_payouts) if rng.random() < 0.3 else None,
                f"operator-{randint(1, 10)}",
                ACTIONS[randrange(len(ACTIONS))],
                "",
                _ts(rng),
            )

    counts["audit_events"] = bulk(
        "INSERT INTO audit_events (refund_id, order_id, payout_id, actor, action, note, created_at)"
        " VALUES (?,?,?,?,?,?,?)",
        audit_rows(),
    )

    # --- recreate indexes ------------------------------------------------------------------------
    for _name, sql in indexes:
        conn.execute(sql)
    conn.commit()
    conn.execute("PRAGMA foreign_keys=ON")
    conn.close()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--orders", type=int, default=600_000)
    parser.add_argument("--refunds", type=int, default=200_000)
    parser.add_argument("--payouts", type=int, default=50_000)
    args = parser.parse_args()

    started = time.perf_counter()
    if args.reset:
        apply_migrations(DB_PATH, reset=True)
    else:
        apply_migrations(DB_PATH, reset=False)
    counts = seed(DB_PATH, args.orders, args.refunds, args.payouts)
    elapsed = time.perf_counter() - started
    total_rows = sum(counts.values())
    print(f"database: {DB_PATH} ({DB_PATH.stat().st_size / 1024 / 1024:.1f} MB)")
    for table, n in counts.items():
        print(f"  {table}: {n:,}")
    print(f"total rows: {total_rows:,}")
    print(f"seed time: {elapsed:.1f}s")


if __name__ == "__main__":
    main()
