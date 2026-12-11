"""Reconciliation tests: the diagnostic must find the seeded
differences in the small fixture database.
"""


def test_reconciliation_finds_duplicate_and_missing_ledger(client, auth_headers):
    r = client.get("/api/reconciliation/run", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    # Refund 1 was paid twice.
    assert body["duplicate_payouts"]["extra_rows"] >= 1
    # Payout 3 (refund 4) has no ledger entry.
    assert body["missing_ledger"]["count"] >= 1
    assert body["payouts"]["count"] >= 3
    assert body["ledger_payout_entries"]["count"] >= 2


def test_reconciliation_reports_batches(client, auth_headers):
    r = client.get("/api/reconciliation/run", headers=auth_headers)
    assert r.status_code == 200
    batches = r.json()["batches"]
    assert len(batches) >= 1
    assert batches[0]["batch_no"] == "STL-202605"
