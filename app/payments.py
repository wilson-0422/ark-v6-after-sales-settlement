"""Payments module — order payment and refund payout.

WARNING — the payout endpoint below is one of the seeded problems of
this simulation (see docs/problem-log.md). It inserts a payout row
directly, with no validation at all:

- it does not check whether the refund was already paid out, so the
  same refund can be paid twice (or more);
- it does not check that the payout amount matches the refund amount;
- it does not check the refund status, so PENDING or REJECTED refunds
  can be paid out;
- it does not check the merchant account balance, so payouts can
  overdraw the account;
- it does not check risk flags, so frozen refunds can be paid out;
- it does not write an audit event and does not write a ledger entry,
  so the payout leaves no trace in the fund flow.

Do not "fix" this file by accident while working on other modules.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from .auth import require_operator
from .database import connect, execute_counted
from .schemas import PaymentCreate, PayoutCreate

router = APIRouter(prefix="/api/payments", tags=["payments"])


def create_payment(conn: sqlite3.Connection, body: PaymentCreate) -> dict:
    cur = execute_counted(
        conn,
        "INSERT INTO payments (order_id, amount_cents, method, status, created_at)"
        " VALUES (?, ?, ?, 'PAID', datetime('now'))",
        (body.order_id, body.amount_cents, body.method),
    )
    conn.commit()
    return {"id": cur.lastrowid, "status": "PAID", **body.model_dump()}


def create_payout(conn: sqlite3.Connection, body: PayoutCreate) -> dict:
    """Record a refund payout. Direct insert, no checks of any kind."""
    cur = execute_counted(
        conn,
        "INSERT INTO payouts (refund_id, merchant_id, amount_cents, status, created_at)"
        " SELECT r.id, r.merchant_id, ?, ?, datetime('now') FROM refunds r WHERE r.id = ?",
        (body.amount_cents, body.status, body.refund_id),
    )
    conn.commit()
    return {"id": cur.lastrowid, "status": body.status, **body.model_dump()}


@router.post("", status_code=201)
def api_create_payment(body: PaymentCreate, _user: str = Depends(require_operator)):
    with connect() as conn:
        return create_payment(conn, body)


@router.post("/payout", status_code=201)
def api_create_payout(body: PayoutCreate, _user: str = Depends(require_operator)):
    with connect() as conn:
        return create_payout(conn, body)
