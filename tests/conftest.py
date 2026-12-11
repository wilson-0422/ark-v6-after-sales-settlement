"""Test setup: a small throwaway database with just enough rows to
exercise the endpoints. The seed data deliberately includes one
duplicate payout and one payout without a ledger entry, so the
reconciliation tests can verify the diagnostic finds them.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

TEST_DB = Path(__file__).resolve().parent / "test.db"
os.environ["ARK_DB"] = str(TEST_DB)

from scripts.migrate import apply as apply_migrations  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _test_db():
    apply_migrations(TEST_DB, reset=True)
    conn = sqlite3.connect(TEST_DB)
    conn.execute(
        "INSERT INTO operators (id, username, role, created_at)"
        " VALUES (1, 'operator', 'operator', '2026-05-01 00:00:00')"
    )
    conn.execute(
        "INSERT INTO merchant_accounts (id, merchant_no, name, balance_cents, status, created_at)"
        " VALUES (1, 'MCH-0001', 'Merchant 1', 10000000, 'ACTIVE', '2026-05-01 00:00:00')"
    )
    conn.execute(
        "INSERT INTO merchant_accounts (id, merchant_no, name, balance_cents, status, created_at)"
        " VALUES (2, 'MCH-0002', 'Merchant 2', 1000, 'ACTIVE', '2026-05-01 00:00:00')"
    )
    for oid in (1, 2, 3):
        conn.execute(
            "INSERT INTO orders (id, order_no, merchant_id, customer_name, total_cents, status, created_at)"
            " VALUES (?, ?, 1, ?, 10000, 'PAID', '2026-05-10 10:00:00')",
            (oid, f"ORD-{oid:07d}", f"Customer {oid}"),
        )
    refunds = [
        (1, "RFD-0000001", 1, 1, "APPROVED", 5000, "2026-05-10 10:00:00"),
        (2, "RFD-0000002", 2, 1, "PENDING", 8000, "2026-05-11 10:00:00"),
        (3, "RFD-0000003", 3, 1, "APPROVED", 6000, "2026-05-12 10:00:00"),
        (4, "RFD-0000004", 1, 2, "COMPLETED", 7000, "2026-05-13 10:00:00"),
    ]
    conn.executemany(
        "INSERT INTO refunds (id, refund_no, order_id, merchant_id, status, amount_cents, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[6]) for r in refunds],
    )
    conn.executemany(
        "INSERT INTO refund_splits (refund_id, kind, amount_cents, created_at) VALUES (?,?,?,?)",
        [
            (1, "CASH", 4000, "2026-05-10 10:00:00"),
            (1, "COUPON", 1000, "2026-05-10 10:00:00"),
            (2, "CASH", 8000, "2026-05-11 10:00:00"),
            (3, "CASH", 6000, "2026-05-12 10:00:00"),
            (4, "CASH", 7000, "2026-05-13 10:00:00"),
        ],
    )
    # Two payouts for refund 1 (a duplicate, by design) and one for
    # refund 4 with no ledger entry (by design).
    conn.executemany(
        "INSERT INTO payouts (id, refund_id, merchant_id, amount_cents, status, created_at)"
        " VALUES (?,?,?,?,?,?)",
        [
            (1, 1, 1, 5000, "COMPLETED", "2026-05-15 10:00:00"),
            (2, 1, 1, 5000, "COMPLETED", "2026-05-15 11:00:00"),
            (3, 4, 2, 7000, "COMPLETED", "2026-05-16 10:00:00"),
        ],
    )
    conn.execute(
        "INSERT INTO ledger_entries (payout_id, refund_id, merchant_id, kind, direction, amount_cents, created_at)"
        " VALUES (1, 1, 1, 'PAYOUT', 'OUT', 5000, '2026-05-15 10:00:00')"
    )
    conn.execute(
        "INSERT INTO ledger_entries (payout_id, refund_id, merchant_id, kind, direction, amount_cents, created_at)"
        " VALUES (2, 1, 1, 'PAYOUT', 'OUT', 5000, '2026-05-15 11:00:00')"
    )
    conn.execute(
        "INSERT INTO settlement_batches (id, batch_no, window_start, window_end, status, created_at)"
        " VALUES (1, 'STL-202605', '2026-05-01 00:00:00', '2026-05-31 23:59:59', 'CLOSED', '2026-05-01 00:00:00')"
    )
    conn.execute(
        "INSERT INTO risk_flags (id, refund_id, flag, status, created_at)"
        " VALUES (1, 3, 'FRAUD_SUSPECT', 'ACTIVE', '2026-05-12 10:00:00')"
    )
    conn.commit()
    conn.close()
    yield
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


@pytest.fixture(scope="session")
def auth_headers(client):
    r = client.post(
        "/api/auth/login", json={"username": "operator", "password": "demo-only-operator"}
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
