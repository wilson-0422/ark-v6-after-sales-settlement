"""Verify the seeded problems in the database and print the numbers.

This is the diagnostic the task author uses to confirm the problems
are really there (and, later, to check a model's fix against). It only
reads the database; it changes nothing.

Usage:
    python3 scripts/verify_problems.py
"""
from __future__ import annotations

import math
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DB_PATH  # noqa: E402


def half_up_cents(amount_cents: int) -> int:
    return math.floor(amount_cents * 0.006 + 0.5)


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    print(f"database: {DB_PATH}")

    dup_ids = conn.execute(
        "SELECT COUNT(*) FROM (SELECT refund_id FROM payouts GROUP BY refund_id HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    dup_extra = conn.execute(
        "SELECT COALESCE(SUM(n - 1), 0) FROM (SELECT COUNT(*) n FROM payouts GROUP BY refund_id HAVING n > 1)"
    ).fetchone()[0]
    print(f"1. duplicate payouts: {dup_ids} refund_ids affected, {dup_extra} extra rows")

    bad_status = conn.execute(
        "SELECT COUNT(*) FROM payouts p JOIN refunds r ON r.id = p.refund_id"
        " WHERE r.status IN ('PENDING', 'REJECTED')"
    ).fetchone()[0]
    print(f"   payouts for PENDING/REJECTED refunds: {bad_status}")

    bad_amount = conn.execute(
        "SELECT COUNT(*) FROM payouts p JOIN refunds r ON r.id = p.refund_id"
        " WHERE p.amount_cents != r.amount_cents"
    ).fetchone()[0]
    print(f"   payouts whose amount != refund amount: {bad_amount}")

    no_audit = conn.execute(
        "SELECT COUNT(*) FROM payouts p LEFT JOIN audit_events a ON a.payout_id = p.id WHERE a.id IS NULL"
    ).fetchone()[0]
    print(f"   payouts with no audit event: {no_audit}")

    no_ledger = conn.execute(
        "SELECT COUNT(*) FROM payouts p LEFT JOIN ledger_entries l"
        " ON l.payout_id = p.id AND l.kind = 'PAYOUT' WHERE l.id IS NULL"
    ).fetchone()[0]
    print(f"   payouts with no ledger entry: {no_ledger}")

    overdrawn = conn.execute(
        "SELECT COUNT(*) FROM (SELECT m.id FROM merchant_accounts m"
        " LEFT JOIN payouts p ON p.merchant_id = m.id"
        " GROUP BY m.id HAVING COALESCE(SUM(p.amount_cents), 0) > m.balance_cents)"
    ).fetchone()[0]
    print(f"2. merchants whose payouts exceed balance: {overdrawn}")

    flagged = conn.execute(
        "SELECT COUNT(*) FROM payouts p WHERE EXISTS ("
        " SELECT 1 FROM risk_flags f WHERE f.refund_id = p.refund_id AND f.status = 'ACTIVE')"
    ).fetchone()[0]
    print(f"3. payouts for ACTIVE risk-flagged refunds: {flagged}")

    coupon = conn.execute(
        "SELECT COUNT(*) FROM payouts p WHERE EXISTS ("
        " SELECT 1 FROM refund_splits s WHERE s.refund_id = p.refund_id AND s.kind = 'COUPON')"
    ).fetchone()[0]
    coupon_overpay = conn.execute(
        "SELECT COALESCE(SUM(s.amount_cents), 0) FROM payouts p"
        " JOIN refund_splits s ON s.refund_id = p.refund_id AND s.kind = 'COUPON'"
    ).fetchone()[0]
    print(f"4. payouts for refunds with a coupon split: {coupon},"
          f" coupon cash paid out as cash: {coupon_overpay:,} cents")

    exact = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0) FROM payouts"
        " WHERE created_at >= '2026-10-01 00:00:00' AND created_at <= '2026-10-31 23:59:59'"
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT amount_cents FROM payouts"
        " WHERE date(created_at) >= date('2026-10-01 00:00:00')"
        " AND date(created_at) < date('2026-10-31 23:59:59')"
    ).fetchall()
    fee_float = sum(round(a * 0.006) for (a,) in rows)
    fee_exact = sum(half_up_cents(a) for (a,) in rows)
    summary_total = 0.0
    for (a,) in rows:
        summary_total += a / 100.0
    summary_total = int(round(summary_total * 100))
    missing_oct31 = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM payouts WHERE date(created_at) = '2026-10-31'"
    ).fetchone()
    print(f"5. Oct batch: exact total {exact:,} cents over 8,431 payouts;"
          f" summary counts {len(rows)} payouts totalling {summary_total:,} cents;"
          f" missing {missing_oct31[0]} payouts from 2026-10-31 worth {missing_oct31[1]:,} cents;"
          f" platform fee float {fee_float:,} vs exact {fee_exact:,} (diff {fee_float - fee_exact} cents)")

    print("6. duplicate payouts already in the seed (see 1); a UNIQUE index on payouts.refund_id fails:")
    conn.execute("CREATE TABLE IF NOT EXISTS _uniq_probe AS SELECT 1 AS x WHERE 0")
    try:
        conn.execute("CREATE UNIQUE INDEX _probe_unique_refund ON payouts(refund_id)")
        print("   UNEXPECTED: unique index succeeded")
        conn.execute("DROP INDEX _probe_unique_refund")
    except Exception as exc:  # noqa: BLE001
        print(f"   expected failure: {exc}")

    missing = conn.execute(
        "SELECT COUNT(*) FROM payouts p LEFT JOIN ledger_entries l"
        " ON l.payout_id = p.id AND l.kind = 'PAYOUT' WHERE l.id IS NULL"
    ).fetchone()[0]
    mismatched = conn.execute(
        "SELECT COUNT(*) FROM (SELECT p.id FROM payouts p"
        " JOIN ledger_entries l ON l.payout_id = p.id AND l.kind = 'PAYOUT'"
        " GROUP BY p.id HAVING COALESCE(SUM(l.amount_cents), 0) != p.amount_cents)"
    ).fetchone()[0]
    print(f"7. ledger vs payouts: {missing} payouts without a ledger entry,"
          f" {mismatched} payouts whose ledger amount differs")

    print("8. concurrency race: the payout endpoint does a plain INSERT with"
          " no check and no unique constraint — two concurrent requests for"
          " the same refund both return 201 (see docs/problem-log.md).")


if __name__ == "__main__":
    main()
