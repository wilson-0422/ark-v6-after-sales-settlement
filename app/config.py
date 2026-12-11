"""Configuration for the after-sales settlement center (simulation)."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("ARK_DB", BASE_DIR / "data" / "app.db"))

# Demo operator account, local simulation only. No real money moves here.
DEMO_USERNAME = "operator"
DEMO_PASSWORD = "demo-only-operator"
DEMO_TOKEN = "demo-token-operator"
