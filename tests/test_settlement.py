"""Settlement batch tests: listing, summary shape and rebuild."""


def test_list_batches(client, auth_headers):
    r = client.get("/api/settlement/batches", headers=auth_headers)
    assert r.status_code == 200
    assert len(r.json()["items"]) >= 1


def test_batch_summary_shape(client, auth_headers):
    r = client.get("/api/settlement/batches/1", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["batch_no"] == "STL-202605"
    assert "total_cents" in body
    assert "platform_fee_cents" in body
    assert "payout_count_in_summary" in body


def test_build_batch_counts_items(client, auth_headers):
    r = client.post("/api/settlement/batches/1/build", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["items_built"] >= 3
