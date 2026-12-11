"""Settlement module — monthly settlement batches.

WARNING — the batch summary below is one of the seeded problems of
this simulation (see docs/problem-log.md):

1. The batch total is accumulated in Python with floats
   (``amount_cents / 100.0`` added up one by one, then rounded back to
   cents). Over thousands of payouts the rounding drifts away from the
   exact integer total.
2. The platform fee (0.6% of each payout) is rounded per payout with
   Python's float ``round()`` (banker's rounding on binary floats),
   then summed — the per-row ties round the wrong way against exact
   half-up integer math, so the fee total is off by cents.
3. The payout window uses ``date(created_at) < date(window_end)``.
   ``window_end`` is a timestamp like ``2026-10-31 23:59:59``, but
   ``date()`` truncates it to ``2026-10-31`` — so every payout on the
   last day of the window is silently dropped from the batch.

``build_batch`` (and the seed) assign items with the correct window
comparison (``created_at >= start AND created_at <= end``), so the
stored items and the summary endpoint disagree with each other. That
disagreement is exactly what the reconciliation endpoint reports.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from .auth import require_operator
from .database import connect, execute_counted

router = APIRouter(prefix="/api/settlement", tags=["settlement"])


def batch_summary(conn: sqlite3.Connection, batch_id: int) -> dict:
    """Batch total as the summary endpoint computes it (float + boundary bug)."""
    batch = execute_counted(
        conn, "SELECT * FROM settlement_batches WHERE id = ?", (batch_id,)
    ).fetchone()
    if batch is None:
        raise HTTPException(status_code=404, detail="batch not found")
    batch = dict(batch)
    rows = execute_counted(
        conn,
        "SELECT amount_cents FROM payouts"
        " WHERE date(created_at) >= date(?) AND date(created_at) < date(?)",
        (batch["window_start"], batch["window_end"]),
    ).fetchall()
    total_dollars = 0.0
    for row in rows:
        total_dollars += row["amount_cents"] / 100.0
    total_cents = int(round(total_dollars * 100))
    # Platform fee: 0.6% of each payout, rounded per payout with float
    # round() and then summed. Float round() is banker's rounding on
    # binary floats, so tie cases round the wrong way versus exact
    # half-up integer math.
    fee_cents = sum(round(row["amount_cents"] * 0.006) for row in rows)
    item_count = execute_counted(
        conn, "SELECT COUNT(*) FROM settlement_items WHERE batch_id = ?", (batch_id,)
    ).fetchone()[0]
    return {
        "batch_id": batch_id,
        "batch_no": batch["batch_no"],
        "window_start": batch["window_start"],
        "window_end": batch["window_end"],
        "payout_count_in_summary": len(rows),
        "total_cents": total_cents,
        "total": str(total_cents // 100) + "." + f"{total_cents % 100:02d}",
        "platform_fee_cents": fee_cents,
        "stored_item_count": item_count,
    }


@router.get("/batches")
def api_list_batches(_user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn, "SELECT * FROM settlement_batches ORDER BY window_start"
        ).fetchall()
        return {"items": [dict(r) for r in rows]}


@router.get("/batches/{batch_id}")
def api_get_batch(batch_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        return batch_summary(conn, batch_id)


@router.post("/batches/{batch_id}/build")
def api_build_batch(batch_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        batch = execute_counted(
            conn, "SELECT * FROM settlement_batches WHERE id = ?", (batch_id,)
        ).fetchone()
        if batch is None:
            raise HTTPException(status_code=404, detail="batch not found")
        batch = dict(batch)
        execute_counted(conn, "DELETE FROM settlement_items WHERE batch_id = ?", (batch_id,))
        rows = execute_counted(
            conn,
            "SELECT id, amount_cents, created_at FROM payouts"
            " WHERE created_at >= ? AND created_at <= ? ORDER BY id",
            (batch["window_start"], batch["window_end"]),
        ).fetchall()
        for row in rows:
            execute_counted(
                conn,
                "INSERT INTO settlement_items (batch_id, payout_id, amount_cents, created_at)"
                " VALUES (?, ?, ?, ?)",
                (batch_id, row["id"], row["amount_cents"], row["created_at"]),
            )
        conn.commit()
        return {"batch_id": batch_id, "batch_no": batch["batch_no"], "items_built": len(rows)}
