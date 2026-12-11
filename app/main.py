"""After-sales settlement center — FastAPI application.

A simulated e-commerce after-sales settlement back office. Operators
use it to pay out refunds and reconcile the fund flow. All data is
fake; no real money moves anywhere in this simulation.
"""
from __future__ import annotations

import time

from fastapi import FastAPI, Request

from . import (
    audit,
    auth,
    ledger,
    logistics,
    merchant_accounts,
    orders,
    payments,
    payouts,
    reconciliation,
    refunds,
    refund_splits,
    risk,
    settlement,
    tickets,
)
from .database import get_query_count, reset_query_count

app = FastAPI(title="After-Sales Settlement Center (simulation)")


@app.middleware("http")
async def query_count_middleware(request: Request, call_next):
    reset_query_count()
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Query-Count"] = str(get_query_count())
    response.headers["X-Elapsed-Ms"] = f"{elapsed_ms:.1f}"
    return response


app.include_router(auth.router)
app.include_router(orders.router)
app.include_router(refunds.router)
app.include_router(refund_splits.router)
app.include_router(logistics.router)
app.include_router(payments.router)
app.include_router(payouts.router)
app.include_router(ledger.router)
app.include_router(settlement.router)
app.include_router(risk.router)
app.include_router(merchant_accounts.router)
app.include_router(tickets.router)
app.include_router(audit.router)
app.include_router(reconciliation.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
