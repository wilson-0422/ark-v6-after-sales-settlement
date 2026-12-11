"""Smoke tests for the out-of-scope flows: order creation, payment
and payout recording. These assert the current behaviour only — a
payout that is recorded here is recorded, nothing more.
"""


def test_create_and_get_order(client, auth_headers):
    r = client.post(
        "/api/orders",
        json={"merchant_id": 1, "customer_name": "Test Buyer", "total_cents": 12345},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    order_id = r.json()["id"]
    r = client.get(f"/api/orders/{order_id}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["customer_name"] == "Test Buyer"


def test_list_orders(client, auth_headers):
    r = client.get("/api/orders?page=1&page_size=5", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["total"] >= 3


def test_payment_and_payout_record_only(client, auth_headers):
    r = client.post(
        "/api/payments",
        json={"order_id": 1, "amount_cents": 5000, "method": "WECHAT"},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    # A payout is recorded as a row; this test does not assert any
    # validation — validation is the task under test.
    r = client.post(
        "/api/payments/payout",
        json={"refund_id": 2, "amount_cents": 8000},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "COMPLETED"
