"""Orders module — order creation and lookup."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from .auth import require_operator
from .database import connect, execute_counted
from .schemas import OrderCreate

router = APIRouter(prefix="/api/orders", tags=["orders"])


def create_order(
    conn: sqlite3.Connection, merchant_id: int, customer_name: str,
    total_cents: int, status: str = "CREATED",
) -> dict:
    next_id = execute_counted(conn, "SELECT COALESCE(MAX(id), 0) + 1 FROM orders").fetchone()[0]
    cur = execute_counted(
        conn,
        "INSERT INTO orders (order_no, merchant_id, customer_name, total_cents, status, created_at)"
        " VALUES (?, ?, ?, ?, ?, datetime('now'))",
        (f"ORD-{next_id:07d}", merchant_id, customer_name, total_cents, status),
    )
    conn.commit()
    return get_order(conn, cur.lastrowid)


def get_order(conn: sqlite3.Connection, order_id: int) -> dict:
    row = execute_counted(conn, "SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="order not found")
    return dict(row)


@router.post("", status_code=201)
def api_create_order(body: OrderCreate, _user: str = Depends(require_operator)):
    with connect() as conn:
        return create_order(conn, body.merchant_id, body.customer_name, body.total_cents, body.status)


@router.get("/{order_id}")
def api_get_order(order_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        return get_order(conn, order_id)


@router.get("")
def api_list_orders(
    page: int = 1, page_size: int = 20, merchant_id: int | None = None,
    _user: str = Depends(require_operator),
):
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)
    where, params = "", []
    if merchant_id is not None:
        where, params = "WHERE merchant_id = ?", [merchant_id]
    with connect() as conn:
        total = execute_counted(conn, f"SELECT COUNT(*) FROM orders {where}", tuple(params)).fetchone()[0]
        rows = execute_counted(
            conn,
            f"SELECT * FROM orders {where} ORDER BY id DESC LIMIT ? OFFSET ?",
            (*params, page_size, (page - 1) * page_size),
        ).fetchall()
        return {"total": total, "page": page, "page_size": page_size, "items": [dict(r) for r in rows]}
