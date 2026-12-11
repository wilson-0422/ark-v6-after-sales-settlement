"""Tickets module — approval / appeal / freeze work orders for refunds."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from .auth import require_operator
from .database import connect, execute_counted
from .schemas import TicketCreate, TicketUpdate

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


@router.post("", status_code=201)
def api_create_ticket(body: TicketCreate, _user: str = Depends(require_operator)):
    with connect() as conn:
        cur = execute_counted(
            conn,
            "INSERT INTO tickets (refund_id, type, status, assignee, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, datetime('now'), datetime('now'))",
            (body.refund_id, body.type, body.status, body.assignee),
        )
        conn.commit()
        return {"id": cur.lastrowid, **body.model_dump()}


@router.get("")
def api_list_tickets(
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
            conn,
            f"SELECT * FROM tickets {where_sql} ORDER BY created_at DESC, id DESC LIMIT 200",
            tuple(params),
        ).fetchall()
        return {"items": [dict(r) for r in rows]}


@router.get("/{ticket_id}")
def api_get_ticket(ticket_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        row = execute_counted(conn, "SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="ticket not found")
        return dict(row)


@router.patch("/{ticket_id}")
def api_update_ticket(ticket_id: int, body: TicketUpdate, _user: str = Depends(require_operator)):
    with connect() as conn:
        row = execute_counted(conn, "SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="ticket not found")
        if body.status is not None:
            execute_counted(
                conn, "UPDATE tickets SET status = ?, updated_at = datetime('now') WHERE id = ?",
                (body.status, ticket_id),
            )
        if body.assignee is not None:
            execute_counted(
                conn, "UPDATE tickets SET assignee = ?, updated_at = datetime('now') WHERE id = ?",
                (body.assignee, ticket_id),
            )
        conn.commit()
        return api_get_ticket(ticket_id, _user)
