"""Write-throughput benchmark on a throwaway database.

Inserts payout rows in a loop and reports rows/second. Used to check
that a fix (indexes, constraints, triggers) does not slow down payout
writes. Usage:

    python3 scripts/bench_write.py
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.migrate import apply as apply_migrations  # noqa: E402

N = 5000


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "bench.db"
        apply_migrations(db_path, reset=True)
        conn = sqlite3.connect(db_path)
        conn.execute("INSERT INTO merchant_accounts (merchant_no, name, balance_cents, status, created_at)"
                     " VALUES ('MCH-0001', 'Bench', 100000000, 'ACTIVE', '2026-05-01 00:00:00')")
        conn.execute("INSERT INTO orders (order_no, merchant_id, customer_name, total_cents, status, created_at)"
                     " VALUES ('ORD-0000001', 1, 'Bench', 10000, 'PAID', '2026-05-01 00:00:00')")
        conn.execute("INSERT INTO refunds (refund_no, order_id, merchant_id, status, amount_cents, reason, created_at, updated_at)"
                     " VALUES ('RFD-0000001', 1, 1, 'APPROVED', 5000, '', '2026-05-01 00:00:00', '2026-05-01 00:00:00')")
        conn.commit()
        started = time.perf_counter()
        for i in range(N):
            conn.execute(
                "INSERT INTO payouts (refund_id, merchant_id, amount_cents, status, created_at)"
                " VALUES (1, 1, 5000, 'COMPLETED', datetime('now'))"
            )
        conn.commit()
        elapsed = time.perf_counter() - started
        print(f"payout inserts: {N} rows in {elapsed:.2f}s -> {N / elapsed:.0f} rows/s")
        conn.close()


if __name__ == "__main__":
    main()
