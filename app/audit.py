"""Audit module — append-only event log for after-sales actions."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from .auth import require_operator
from .database import connect, execute_counted
from .schemas import AuditCreate

router = APIRouter(prefix="/api/audit", tags=["audit"])


def log_event(
    conn: sqlite3.Connection, actor: str, action: str,
    refund_id=None, order_id=None, payout_id=None, note="",
) -> int:
    cur = execute_counted(
        conn,
        "INSERT INTO audit_events (refund_id, order_id, payout_id, actor, action, note, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, datetime('now'))",
        (refund_id, order_id, payout_id, actor, action, note),
    )
    conn.commit()
    return cur.lastrowid


@router.post("", status_code=201)
def api_log_event(body: AuditCreate, _user: str = Depends(require_operator)):
    with connect() as conn:
        event_id = log_event(
            conn, body.actor, body.action, body.refund_id, body.order_id, body.payout_id, body.note
        )
        return {"id": event_id, **body.model_dump()}


@router.get("/refund/{refund_id}")
def api_events_for_refund(refund_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn,
            "SELECT * FROM audit_events WHERE refund_id = ? ORDER BY created_at DESC, id DESC LIMIT 100",
            (refund_id,),
        ).fetchall()
        return {"refund_id": refund_id, "items": [dict(r) for r in rows]}


@router.get("/payout/{payout_id}")
def api_events_for_payout(payout_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn,
            "SELECT * FROM audit_events WHERE payout_id = ? ORDER BY created_at DESC, id DESC LIMIT 100",
            (payout_id,),
        ).fetchall()
        return {"payout_id": payout_id, "items": [dict(r) for r in rows]}
