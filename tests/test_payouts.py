"""Payout read-side tests. They document the current behaviour: the
same refund can be paid out more than once, and the read side shows
it. None of these tests asserts that a payout is blocked.
"""


def test_payouts_for_refund_show_duplicates(client, auth_headers):
    r = client.get("/api/payouts/refund/1", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 2
    assert body["total_cents"] == 10000


def test_duplicate_payout_is_accepted(client, auth_headers):
    # Refund 4 already has one payout in the fixture; paying it again
    # is accepted by the current endpoint.
    r = client.post(
        "/api/payments/payout",
        json={"refund_id": 4, "amount_cents": 7000},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    r = client.get("/api/payouts/refund/4", headers=auth_headers)
    assert r.json()["count"] == 2


def test_payout_for_pending_refund_is_accepted(client, auth_headers):
    r = client.post(
        "/api/payments/payout",
        json={"refund_id": 2, "amount_cents": 8000},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text


def test_splits_show_coupon_portion(client, auth_headers):
    r = client.get("/api/splits/refund/1", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["refund_amount_cents"] == 5000
    assert body["cash_cents"] == 4000
    assert body["coupon_cents"] == 1000


def test_risk_flag_visible(client, auth_headers):
    r = client.get("/api/risk/refund/3", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["active_count"] == 1
