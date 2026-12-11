"""Refunds module — refund list and refund detail.

The list returns, for the current filter: the total number of matching
refunds, the page of items, and the total refunded amount over ALL
matching refunds (computed with integer SQL SUM, in cents — not in
floats). Each item carries its order number and its split summary
(cash / balance / coupon) so the settlement desk can see at a glance
how much of a refund is real money.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from .auth import require_operator
from .database import connect, execute_counted

router = APIRouter(prefix="/api/refunds", tags=["refunds"])

VALID_SORTS = {"created_at": "created_at", "amount_cents": "amount_cents", "id": "id"}
VALID_STATUSES = {"PENDING", "APPROVED", "REJECTED", "COMPLETED"}


def list_refunds(
    conn: sqlite3.Connection,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    merchant_id: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> dict:
    if status is not None and status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"unknown status: {status}")
    sort_col = VALID_SORTS.get(sort_by)
    if sort_col is None:
        raise HTTPException(status_code=400, detail=f"unknown sort_by: {sort_by}")
    direction = "DESC" if sort_dir.lower() == "desc" else "ASC"
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)

    where, params = [], []
    if status:
        where.append("status = ?")
        params.append(status)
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

    total = execute_counted(
        conn, f"SELECT COUNT(*) FROM refunds {where_sql}", tuple(params)
    ).fetchone()[0]
    total_cents = execute_counted(
        conn, f"SELECT COALESCE(SUM(amount_cents), 0) FROM refunds {where_sql}", tuple(params)
    ).fetchone()[0]

    rows = execute_counted(
        conn,
        "SELECT r.*, o.order_no FROM refunds r"
        " LEFT JOIN orders o ON o.id = r.order_id"
        f" {where_sql} ORDER BY r.{sort_col} {direction}, r.id {direction}"
        " LIMIT ? OFFSET ?",
        (*params, page_size, (page - 1) * page_size),
    ).fetchall()

    items = []
    for row in rows:
        refund = dict(row)
        splits = execute_counted(
            conn,
            "SELECT kind, SUM(amount_cents) AS s FROM refund_splits"
            " WHERE refund_id = ? GROUP BY kind",
            (refund["id"],),
        ).fetchall()
        refund["splits"] = {s["kind"]: s["s"] for s in splits}
        items.append(refund)

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "amount_total_cents": total_cents,
        "items": items,
    }


def get_refund(conn: sqlite3.Connection, refund_id: int) -> dict:
    row = execute_counted(conn, "SELECT * FROM refunds WHERE id = ?", (refund_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="refund not found")
    refund = dict(row)
    order_row = execute_counted(
        conn, "SELECT * FROM orders WHERE id = ?", (refund["order_id"],)
    ).fetchone()
    refund["order_no"] = order_row["order_no"] if order_row else None
    splits = execute_counted(
        conn, "SELECT * FROM refund_splits WHERE refund_id = ? ORDER BY id", (refund_id,)
    ).fetchall()
    refund["splits"] = [dict(s) for s in splits]
    return refund


@router.get("")
def api_list_refunds(
    page: int = 1,
    page_size: int = 20,
    status: str | None = Query(default=None),
    merchant_id: int | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    _user: str = Depends(require_operator),
):
    with connect() as conn:
        return list_refunds(conn, page, page_size, status, merchant_id, start_date, end_date, sort_by, sort_dir)


@router.get("/{refund_id}")
def api_get_refund(refund_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        return get_refund(conn, refund_id)
