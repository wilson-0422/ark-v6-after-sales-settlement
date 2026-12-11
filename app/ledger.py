"""Ledger module — fund-flow entries for the settlement center.

Every payout is supposed to leave exactly one PAYOUT ledger entry with
the same amount. In the seeded data that is not always true (see
docs/problem-log.md): some payouts have no ledger entry at all, and
some have an entry whose amount differs from the payout.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import require_operator
from .database import connect, execute_counted

router = APIRouter(prefix="/api/ledger", tags=["ledger"])


@router.get("")
def api_list_entries(
    page: int = 1,
    page_size: int = 20,
    merchant_id: int | None = Query(default=None),
    refund_id: int | None = Query(default=None),
    payout_id: int | None = Query(default=None),
    kind: str | None = Query(default=None),
    _user: str = Depends(require_operator),
):
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)
    where, params = [], []
    if merchant_id is not None:
        where.append("merchant_id = ?")
        params.append(merchant_id)
    if refund_id is not None:
        where.append("refund_id = ?")
        params.append(refund_id)
    if payout_id is not None:
        where.append("payout_id = ?")
        params.append(payout_id)
    if kind:
        where.append("kind = ?")
        params.append(kind)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    with connect() as conn:
        total = execute_counted(conn, f"SELECT COUNT(*) FROM ledger_entries {where_sql}", tuple(params)).fetchone()[0]
        total_cents = execute_counted(
            conn, f"SELECT COALESCE(SUM(amount_cents), 0) FROM ledger_entries {where_sql}", tuple(params)
        ).fetchone()[0]
        rows = execute_counted(
            conn,
            f"SELECT * FROM ledger_entries {where_sql} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            (*params, page_size, (page - 1) * page_size),
        ).fetchall()
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "amount_total_cents": total_cents,
            "items": [dict(r) for r in rows],
        }


@router.get("/payout/{payout_id}")
def api_entries_for_payout(payout_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn, "SELECT * FROM ledger_entries WHERE payout_id = ? ORDER BY id", (payout_id,)
        ).fetchall()
        items = [dict(r) for r in rows]
        return {
            "payout_id": payout_id,
            "count": len(items),
            "total_cents": sum(r["amount_cents"] for r in items),
            "items": items,
        }
