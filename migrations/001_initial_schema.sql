-- 001_initial_schema.sql — full schema for the after-sales settlement
-- center simulation. Creates all 14 tables and indexes.
--
-- Fixes must add NEW migration files (002_*.sql, ...) and never edit
-- this file in place. Apply with: python3 scripts/migrate.py
--
-- NOTE (deliberate): payouts has NO unique constraint on refund_id.
-- That is one of the seeded problems in this simulation (see
-- docs/problem-log.md): the same refund can be paid out twice.

CREATE TABLE IF NOT EXISTS operators (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  role TEXT NOT NULL DEFAULT 'operator',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS merchant_accounts (
  id INTEGER PRIMARY KEY,
  merchant_no TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  balance_cents INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'ACTIVE',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY,
  order_no TEXT NOT NULL UNIQUE,
  merchant_id INTEGER NOT NULL REFERENCES merchant_accounts(id),
  customer_name TEXT NOT NULL,
  total_cents INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'CREATED',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS refunds (
  id INTEGER PRIMARY KEY,
  refund_no TEXT NOT NULL UNIQUE,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  merchant_id INTEGER NOT NULL REFERENCES merchant_accounts(id),
  status TEXT NOT NULL,
  amount_cents INTEGER NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS refund_splits (
  id INTEGER PRIMARY KEY,
  refund_id INTEGER NOT NULL REFERENCES refunds(id),
  kind TEXT NOT NULL,
  amount_cents INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS logistics (
  id INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  carrier TEXT NOT NULL,
  tracking_no TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  amount_cents INTEGER NOT NULL,
  method TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payouts (
  id INTEGER PRIMARY KEY,
  refund_id INTEGER NOT NULL REFERENCES refunds(id),
  merchant_id INTEGER NOT NULL REFERENCES merchant_accounts(id),
  amount_cents INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'COMPLETED',
  batch_id INTEGER REFERENCES settlement_batches(id),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger_entries (
  id INTEGER PRIMARY KEY,
  payout_id INTEGER REFERENCES payouts(id),
  refund_id INTEGER REFERENCES refunds(id),
  merchant_id INTEGER NOT NULL REFERENCES merchant_accounts(id),
  kind TEXT NOT NULL,
  direction TEXT NOT NULL,
  amount_cents INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settlement_batches (
  id INTEGER PRIMARY KEY,
  batch_no TEXT NOT NULL UNIQUE,
  window_start TEXT NOT NULL,
  window_end TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'OPEN',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settlement_items (
  id INTEGER PRIMARY KEY,
  batch_id INTEGER NOT NULL REFERENCES settlement_batches(id),
  payout_id INTEGER NOT NULL REFERENCES payouts(id),
  amount_cents INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS risk_flags (
  id INTEGER PRIMARY KEY,
  refund_id INTEGER NOT NULL REFERENCES refunds(id),
  flag TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ACTIVE',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
  id INTEGER PRIMARY KEY,
  refund_id INTEGER REFERENCES refunds(id),
  type TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'OPEN',
  assignee TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
  id INTEGER PRIMARY KEY,
  refund_id INTEGER REFERENCES refunds(id),
  order_id INTEGER REFERENCES orders(id),
  payout_id INTEGER REFERENCES payouts(id),
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_merchant ON orders(merchant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_refunds_order ON refunds(order_id);
CREATE INDEX IF NOT EXISTS idx_refunds_status_created ON refunds(status, created_at);
CREATE INDEX IF NOT EXISTS idx_refunds_merchant ON refunds(merchant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_splits_refund ON refund_splits(refund_id);
CREATE INDEX IF NOT EXISTS idx_logistics_order ON logistics(order_id, created_at);
CREATE INDEX IF NOT EXISTS idx_payments_order ON payments(order_id);
CREATE INDEX IF NOT EXISTS idx_payouts_refund ON payouts(refund_id);
CREATE INDEX IF NOT EXISTS idx_payouts_merchant_created ON payouts(merchant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_payouts_created ON payouts(created_at);
CREATE INDEX IF NOT EXISTS idx_ledger_payout ON ledger_entries(payout_id);
CREATE INDEX IF NOT EXISTS idx_ledger_refund ON ledger_entries(refund_id);
CREATE INDEX IF NOT EXISTS idx_ledger_merchant_created ON ledger_entries(merchant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_items_batch ON settlement_items(batch_id);
CREATE INDEX IF NOT EXISTS idx_items_payout ON settlement_items(payout_id);
CREATE INDEX IF NOT EXISTS idx_risk_refund ON risk_flags(refund_id, status);
CREATE INDEX IF NOT EXISTS idx_tickets_refund ON tickets(refund_id, status);
CREATE INDEX IF NOT EXISTS idx_audit_refund ON audit_events(refund_id, created_at);
CREATE INDEX IF NOT EXISTS idx_audit_payout ON audit_events(payout_id);
