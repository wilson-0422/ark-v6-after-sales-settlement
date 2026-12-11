"""Logistics module — shipment tracking for orders."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .auth import require_operator
from .database import connect, execute_counted
from .schemas import LogisticsCreate

router = APIRouter(prefix="/api/logistics", tags=["logistics"])


class LogisticsStatus(BaseModel):
    status: str


def latest_for_order(conn: sqlite3.Connection, order_id: int) -> dict | None:
    row = execute_counted(
        conn,
        "SELECT * FROM logistics WHERE order_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
        (order_id,),
    ).fetchone()
    return dict(row) if row else None


@router.get("/order/{order_id}")
def api_latest_for_order(order_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        row = latest_for_order(conn, order_id)
        if row is None:
            raise HTTPException(status_code=404, detail="no logistics record for order")
        return row


@router.get("/order/{order_id}/history")
def api_history_for_order(order_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn,
            "SELECT * FROM logistics WHERE order_id = ? ORDER BY created_at DESC, id DESC",
            (order_id,),
        ).fetchall()
        return {"order_id": order_id, "items": [dict(r) for r in rows]}


@router.post("", status_code=201)
def api_create_logistics(body: LogisticsCreate, _user: str = Depends(require_operator)):
    with connect() as conn:
        cur = execute_counted(
            conn,
            "INSERT INTO logistics (order_id, carrier, tracking_no, status, created_at)"
            " VALUES (?, ?, ?, ?, datetime('now'))",
            (body.order_id, body.carrier, body.tracking_no, body.status),
        )
        conn.commit()
        return {"id": cur.lastrowid, **body.model_dump()}
