"""Risk module — risk flags (freezes) on refunds.

A refund with an ACTIVE risk flag is supposed to be frozen: no payout
may be made for it until the flag is cleared. The payout endpoint does
not check this table at all (see docs/problem-log.md).
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from .auth import require_operator
from .database import connect, execute_counted
from .schemas import RiskFlagCreate

router = APIRouter(prefix="/api/risk", tags=["risk"])


@router.get("/flags")
def api_list_flags(
    status: str | None = None, refund_id: int | None = None,
    _user: str = Depends(require_operator),
):
    where, params = [], []
    if status:
        where.append("status = ?")
        params.append(status)
    if refund_id is not None:
        where.append("refund_id = ?")
        params.append(refund_id)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    with connect() as conn:
        rows = execute_counted(
            conn, f"SELECT * FROM risk_flags {where_sql} ORDER BY created_at DESC, id DESC LIMIT 200",
            tuple(params),
        ).fetchall()
        return {"items": [dict(r) for r in rows]}


@router.post("/flags", status_code=201)
def api_create_flag(body: RiskFlagCreate, _user: str = Depends(require_operator)):
    with connect() as conn:
        cur = execute_counted(
            conn,
            "INSERT INTO risk_flags (refund_id, flag, status, created_at)"
            " VALUES (?, ?, ?, datetime('now'))",
            (body.refund_id, body.flag, body.status),
        )
        conn.commit()
        return {"id": cur.lastrowid, **body.model_dump()}


@router.post("/flags/{flag_id}/clear")
def api_clear_flag(flag_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        row = execute_counted(conn, "SELECT * FROM risk_flags WHERE id = ?", (flag_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="flag not found")
        execute_counted(
            conn, "UPDATE risk_flags SET status = 'CLEARED' WHERE id = ?", (flag_id,)
        )
        conn.commit()
        return {"id": flag_id, "status": "CLEARED"}


@router.get("/refund/{refund_id}")
def api_flags_for_refund(refund_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn,
            "SELECT * FROM risk_flags WHERE refund_id = ? ORDER BY created_at DESC, id DESC",
            (refund_id,),
        ).fetchall()
        items = [dict(r) for r in rows]
        active = [r for r in items if r["status"] == "ACTIVE"]
        return {"refund_id": refund_id, "active_count": len(active), "items": items}
