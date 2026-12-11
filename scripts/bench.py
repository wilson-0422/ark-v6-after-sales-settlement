"""Benchmark payout creation, reconciliation and settlement summary.

Runs each scenario 5 times against the seeded database and reports the
median. Usage:

    python3 scripts/bench.py
"""
from __future__ import annotations

import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("ARK_DB", str(Path(__file__).resolve().parent.parent / "data" / "app.db"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

RUNS = 5


def login(client: TestClient) -> dict:
    r = client.post(
        "/api/auth/login", json={"username": "operator", "password": "demo-only-operator"}
    )
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def timeit(fn, runs: int = RUNS) -> tuple[float, list[float]]:
    samples = []
    for _ in range(runs):
        started = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - started) * 1000)
    return statistics.median(samples), samples


def main() -> None:
    client = TestClient(app)
    headers = login(client)

    def create_payout():
        # A fresh refund each time so the insert itself is what we measure.
        r = client.post(
            "/api/payments/payout",
            json={"refund_id": 199_999, "amount_cents": 12345},
            headers=headers,
        )
        assert r.status_code == 201, r.text

    def reconciliation():
        r = client.get("/api/reconciliation/run", headers=headers)
        assert r.status_code == 200, r.text

    def settlement_summary():
        r = client.get("/api/settlement/batches/6", headers=headers)
        assert r.status_code == 200, r.text

    def refund_list():
        r = client.get("/api/refunds?page=1&page_size=20", headers=headers)
        assert r.status_code == 200, r.text

    rows = []
    for name, fn in [
        ("POST /api/payments/payout (1 payout)", create_payout),
        ("GET /api/reconciliation/run (full)", reconciliation),
        ("GET /api/settlement/batches/6 (Oct summary)", settlement_summary),
        ("GET /api/refunds (page 1)", refund_list),
    ]:
        median, samples = timeit(fn)
        rows.append((name, median, samples))

    print(f"{'scenario':<50} {'median':>10}  runs (ms)")
    for name, median, samples in rows:
        print(f"{name:<50} {median:>9.1f}ms  " + ", ".join(f"{s:.0f}" for s in samples))


if __name__ == "__main__":
    main()
