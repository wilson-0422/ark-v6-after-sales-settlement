"""Apply migration files in order to data/app.db.

Usage:
    python3 scripts/migrate.py            # apply pending migrations
    python3 scripts/migrate.py --reset    # delete the DB and apply all

Applied files are recorded in the schema_migrations table, so running
the script twice is safe. A fix must add a NEW migration file and
never edit 001_initial_schema.sql in place.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DB_PATH  # noqa: E402

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def apply(db_path: Path, reset: bool = False) -> list[str]:
    if reset and db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (filename TEXT PRIMARY KEY)"
        )
        applied = {r[0] for r in conn.execute("SELECT filename FROM schema_migrations")}
        newly = []
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if path.name in applied:
                continue
            conn.executescript(path.read_text())
            conn.execute("INSERT INTO schema_migrations VALUES (?)", (path.name,))
            newly.append(path.name)
        conn.commit()
        return newly
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()
    newly = apply(DB_PATH, reset=args.reset)
    print(f"database: {DB_PATH}")
    print(f"applied: {newly if newly else '(none pending)'}")


if __name__ == "__main__":
    main()
