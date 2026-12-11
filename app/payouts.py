"""Payouts module — read side of refund payouts.

Lists payouts, fetches one payout, and shows every payout for a given
refund (this is where a duplicate payout first becomes visible: the
same refund_id appears two or more times).
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import require_operator
from .database import connect, execute_counted

router = APIRouter(prefix="/api/payouts", tags=["payouts"])


def get_payout(conn: sqlite3.Connection, payout_id: int) -> dict:
    row = execute_counted(conn, "SELECT * FROM payouts WHERE id = ?", (payout_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="payout not found")
    return dict(row)


@router.get("")
def api_list_payouts(
    page: int = 1,
    page_size: int = 20,
    refund_id: int | None = Query(default=None),
    merchant_id: int | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    _user: str = Depends(require_operator),
):
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)
    where, params = [], []
    if refund_id is not None:
        where.append("refund_id = ?")
        params.append(refund_id)
    if merchant_id is not None:
        where.append("merchant_id = ?")
        params.append(merchant_id)
    if start_date:
        where.append("date(created_at) >= date(?)")
        params.append(start_date)
    if end_date:
        where.append("date(created_at) <= date(?)")
        params.append(end_date)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    with connect() as conn:
        total = execute_counted(conn, f"SELECT COUNT(*) FROM payouts {where_sql}", tuple(params)).fetchone()[0]
        total_cents = execute_counted(
            conn, f"SELECT COALESCE(SUM(amount_cents), 0) FROM payouts {where_sql}", tuple(params)
        ).fetchone()[0]
        rows = execute_counted(
            conn,
            f"SELECT * FROM payouts {where_sql} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            (*params, page_size, (page - 1) * page_size),
        ).fetchall()
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "amount_total_cents": total_cents,
            "items": [dict(r) for r in rows],
        }


@router.get("/{payout_id}")
def api_get_payout(payout_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        payout = get_payout(conn, payout_id)
        refund = execute_counted(
            conn, "SELECT * FROM refunds WHERE id = ?", (payout["refund_id"],)
        ).fetchone()
        payout["refund"] = dict(refund) if refund else None
        return payout


@router.get("/refund/{refund_id}")
def api_payouts_for_refund(refund_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn, "SELECT * FROM payouts WHERE refund_id = ? ORDER BY created_at, id", (refund_id,)
        ).fetchall()
        items = [dict(r) for r in rows]
        return {
            "refund_id": refund_id,
            "count": len(items),
            "total_cents": sum(r["amount_cents"] for r in items),
            "items": items,
        }
