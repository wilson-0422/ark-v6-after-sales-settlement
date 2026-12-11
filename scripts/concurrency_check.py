"""Concurrency check for the payout endpoint (throwaway use only).

Fires 10 concurrent POST /api/payments/payout calls for the same
refund and prints how many returned 201. Expected on the unfixed
code: all 10 return 201.

Run against a throwaway database copy, not the seeded one:

    cp data/app.db /tmp/conc-test.db
    ARK_DB=/tmp/conc-test.db .venv/bin/python -m uvicorn app.main:app --port 8002 &
    .venv/bin/python scripts/concurrency_check.py

Note: trust_env=False — the sandbox sets proxy variables whose
NO_PROXY list breaks httpx's proxy parsing.
"""
import concurrent.futures

import httpx

BASE = "http://127.0.0.1:8002"
HEADERS = {"Authorization": "Bearer demo-token-operator"}
REFUND_ID = 199998


def fire(i: int) -> int:
    with httpx.Client(base_url=BASE, timeout=30, trust_env=False) as c:
        r = c.post(
            "/api/payments/payout",
            json={"refund_id": REFUND_ID, "amount_cents": 12345},
            headers=HEADERS,
        )
        return r.status_code


def main() -> None:
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        codes = list(ex.map(fire, range(10)))
    print("status codes:", codes, "-> 201 count:", codes.count(201))
    with httpx.Client(base_url=BASE, timeout=30, trust_env=False) as c:
        r = c.get(f"/api/payouts/refund/{REFUND_ID}", headers=HEADERS)
        body = r.json()
        print("payouts for refund", REFUND_ID, ":", body["count"], "total:", body["total_cents"])


if __name__ == "__main__":
    main()
