"""Merchant accounts module — merchant balances and statements.

Payouts are supposed to be funded from the merchant's account balance,
but the payout endpoint never checks the balance and never decrements
it, so a merchant can be paid out far beyond what the account holds
(see docs/problem-log.md). The statement endpoint below makes the
overdraft visible: it compares the account balance with the cumulative
payouts for the merchant.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from .auth import require_operator
from .database import connect, execute_counted

router = APIRouter(prefix="/api/merchants", tags=["merchants"])


@router.get("")
def api_list_merchants(_user: str = Depends(require_operator)):
    with connect() as conn:
        rows = execute_counted(
            conn, "SELECT * FROM merchant_accounts ORDER BY id LIMIT 500"
        ).fetchall()
        return {"items": [dict(r) for r in rows]}


@router.get("/{merchant_id}")
def api_get_merchant(merchant_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        row = execute_counted(
            conn, "SELECT * FROM merchant_accounts WHERE id = ?", (merchant_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="merchant not found")
        return dict(row)


@router.get("/{merchant_id}/statement")
def api_merchant_statement(merchant_id: int, _user: str = Depends(require_operator)):
    with connect() as conn:
        merchant = execute_counted(
            conn, "SELECT * FROM merchant_accounts WHERE id = ?", (merchant_id,)
        ).fetchone()
        if merchant is None:
            raise HTTPException(status_code=404, detail="merchant not found")
        merchant = dict(merchant)
        payout_total = execute_counted(
            conn,
            "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM payouts WHERE merchant_id = ?",
            (merchant_id,),
        ).fetchone()
        refund_total = execute_counted(
            conn,
            "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM refunds WHERE merchant_id = ?",
            (merchant_id,),
        ).fetchone()
        return {
            "merchant_id": merchant_id,
            "merchant_no": merchant["merchant_no"],
            "balance_cents": merchant["balance_cents"],
            "payout_count": payout_total[0],
            "payout_total_cents": payout_total[1],
            "refund_count": refund_total[0],
            "refund_total_cents": refund_total[1],
            "overdrawn_cents": max(0, payout_total[1] - merchant["balance_cents"]),
        }
