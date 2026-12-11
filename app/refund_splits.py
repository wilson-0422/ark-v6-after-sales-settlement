"""Refund splits module — how a refund is divided across payment methods.

A refund is split into up to three kinds:

- ``CASH`` — money that left through the original payment channel and
  must be paid out;
- ``BALANCE`` — money returned to the customer's in-app balance;
- ``COUPON`` — the coupon portion of the order, which was never cash
  and must NOT be paid out as cash.

The payout endpoint pays the refund's full ``amount_cents`` and never
looks at this table, so the coupon portion is paid out as cash as well
(see docs/problem-log.md).
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from .auth import require_operator
from .database import connect, execute_counted

router = APIRouter(prefix="/api/splits", tags=["splits"])


@router.get("/refund/{refund_id}")
def api_splits_for_refund(refund_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn, "SELECT * FROM refund_splits WHERE refund_id = ? ORDER BY id", (refund_id,)
        ).fetchall()
        items = [dict(r) for r in rows]
        totals: dict[str, int] = {}
        for row in items:
            totals[row["kind"]] = totals.get(row["kind"], 0) + row["amount_cents"]
        refund = execute_counted(
            conn, "SELECT amount_cents FROM refunds WHERE id = ?", (refund_id,)
        ).fetchone()
        return {
            "refund_id": refund_id,
            "refund_amount_cents": refund["amount_cents"] if refund else None,
            "cash_cents": totals.get("CASH", 0),
            "balance_cents": totals.get("BALANCE", 0),
            "coupon_cents": totals.get("COUPON", 0),
            "splits_total_cents": sum(totals.values()),
            "items": items,
        }
