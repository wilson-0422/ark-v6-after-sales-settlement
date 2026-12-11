"""Reconciliation module — the diagnostic tool for the settlement center.

Compares payouts against the ledger, finds duplicate payouts, flags
merchants whose payouts exceed their balance, and checks each
settlement batch's summary against the exact integer totals. This
endpoint itself is implemented with exact integer SQL; it reports the
differences, it does not hide them.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query

from .auth import require_operator
from .database import connect, execute_counted

router = APIRouter(prefix="/api/reconciliation", tags=["reconciliation"])


def run_reconciliation(conn: sqlite3.Connection, start_date: str | None, end_date: str | None) -> dict:
    p_conds, p_params = [], []
    if start_date:
        p_conds.append("date(p.created_at) >= date(?)")
        p_params.append(start_date)
    if end_date:
        p_conds.append("date(p.created_at) <= date(?)")
        p_params.append(end_date)
    p_where = ("WHERE " + " AND ".join(p_conds)) if p_conds else ""

    l_conds, l_params = [], []
    if start_date:
        l_conds.append("date(created_at) >= date(?)")
        l_params.append(start_date)
    if end_date:
        l_conds.append("date(created_at) <= date(?)")
        l_params.append(end_date)
    l_where = ("WHERE " + " AND ".join(l_conds)) if l_conds else ""

    payout_row = execute_counted(
        conn,
        f"SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM payouts p {p_where}",
        tuple(p_params),
    ).fetchone()
    ledger_row = execute_counted(
        conn,
        "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM ledger_entries"
        f" {l_where} AND kind = 'PAYOUT'" if l_where else
        "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM ledger_entries WHERE kind = 'PAYOUT'",
        tuple(l_params),
    ).fetchone()

    missing_where = "WHERE l.id IS NULL" + (" AND " + " AND ".join(p_conds) if p_conds else "")
    missing = execute_counted(
        conn,
        "SELECT p.id, p.refund_id, p.amount_cents FROM payouts p"
        " LEFT JOIN ledger_entries l ON l.payout_id = p.id AND l.kind = 'PAYOUT'"
        f" {missing_where} ORDER BY p.id LIMIT 20",
        tuple(p_params),
    ).fetchall()
    missing_count = execute_counted(
        conn,
        "SELECT COUNT(*) FROM payouts p"
        " LEFT JOIN ledger_entries l ON l.payout_id = p.id AND l.kind = 'PAYOUT'"
        f" {missing_where}",
        tuple(p_params),
    ).fetchone()[0]

    mm_where = ("WHERE " + " AND ".join(p_conds)) if p_conds else ""
    mismatched = execute_counted(
        conn,
        "SELECT p.id, p.refund_id, p.amount_cents AS payout_cents,"
        " COALESCE(SUM(l.amount_cents), 0) AS ledger_cents"
        " FROM payouts p JOIN ledger_entries l ON l.payout_id = p.id AND l.kind = 'PAYOUT'"
        f" {mm_where} GROUP BY p.id HAVING ledger_cents != p.amount_cents ORDER BY p.id LIMIT 20",
        tuple(p_params),
    ).fetchall()
    mismatched_count = execute_counted(
        conn,
        "SELECT COUNT(*) FROM ("
        " SELECT p.id FROM payouts p"
        " JOIN ledger_entries l ON l.payout_id = p.id AND l.kind = 'PAYOUT'"
        f" {mm_where} GROUP BY p.id HAVING COALESCE(SUM(l.amount_cents), 0) != p.amount_cents)",
        tuple(p_params),
    ).fetchone()[0]

    dupes = execute_counted(
        conn,
        "SELECT refund_id, COUNT(*) AS n, SUM(amount_cents) AS total_cents"
        " FROM payouts GROUP BY refund_id HAVING n > 1 ORDER BY n DESC, refund_id LIMIT 20",
    ).fetchall()
    dupes_affected = execute_counted(
        conn,
        "SELECT COUNT(*) FROM (SELECT refund_id FROM payouts GROUP BY refund_id HAVING COUNT(*) > 1)",
    ).fetchone()[0]
    dupes_extra = execute_counted(
        conn,
        "SELECT COALESCE(SUM(n - 1), 0) FROM (SELECT COUNT(*) AS n FROM payouts GROUP BY refund_id HAVING n > 1)",
    ).fetchone()[0]

    overdrawn = execute_counted(
        conn,
        "SELECT m.id, m.merchant_no, m.balance_cents,"
        " COALESCE(SUM(p.amount_cents), 0) AS payout_total_cents"
        " FROM merchant_accounts m LEFT JOIN payouts p ON p.merchant_id = m.id"
        " GROUP BY m.id HAVING payout_total_cents > m.balance_cents"
        " ORDER BY payout_total_cents - m.balance_cents DESC LIMIT 20",
    ).fetchall()
    overdrawn_count = execute_counted(
        conn,
        "SELECT COUNT(*) FROM ("
        " SELECT m.id FROM merchant_accounts m LEFT JOIN payouts p ON p.merchant_id = m.id"
        " GROUP BY m.id HAVING COALESCE(SUM(p.amount_cents), 0) > m.balance_cents)",
    ).fetchone()[0]

    batches = []
    for b in execute_counted(
        conn, "SELECT * FROM settlement_batches ORDER BY window_start"
    ).fetchall():
        b = dict(b)
        exact = execute_counted(
            conn,
            "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM payouts"
            " WHERE created_at >= ? AND created_at <= ?",
            (b["window_start"], b["window_end"]),
        ).fetchone()
        stored = execute_counted(
            conn,
            "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM settlement_items WHERE batch_id = ?",
            (b["id"],),
        ).fetchone()
        batches.append({
            "batch_no": b["batch_no"],
            "window": f"{b['window_start']} ~ {b['window_end']}",
            "exact_payout_count": exact[0],
            "exact_total_cents": exact[1],
            "stored_item_count": stored[0],
            "stored_total_cents": stored[1],
        })

    return {
        "window": {"start_date": start_date, "end_date": end_date},
        "payouts": {"count": payout_row[0], "total_cents": payout_row[1]},
        "ledger_payout_entries": {"count": ledger_row[0], "total_cents": ledger_row[1]},
        "missing_ledger": {"count": missing_count, "sample": [dict(r) for r in missing]},
        "amount_mismatched": {"count": mismatched_count, "sample": [dict(r) for r in mismatched]},
        "duplicate_payouts": {
            "refund_ids_affected": dupes_affected,
            "extra_rows": dupes_extra,
            "sample": [dict(r) for r in dupes],
        },
        "overdrawn_merchants": {"count": overdrawn_count, "sample": [dict(r) for r in overdrawn]},
        "batches": batches,
    }


@router.get("/run")
def api_run_reconciliation(
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    _user: str = Depends(require_operator),
):
    with connect() as conn:
        return run_reconciliation(conn, start_date, end_date)
