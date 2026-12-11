# API

Base URL: `http://127.0.0.1:8000`. Every endpoint except `/api/health`
and `/api/auth/login` needs `Authorization: Bearer demo-token-operator`.
Every response carries `X-Query-Count` and `X-Elapsed-Ms` headers.

Login (demo account, local simulation only):

```bash
curl -s -X POST localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"operator","password":"demo-only-operator"}'
```

## Auth

| Method | Path | Description |
|---|---|---|
| POST | `/api/auth/login` | Demo login, returns a bearer token |

## Orders

| Method | Path | Description |
|---|---|---|
| POST | `/api/orders` | Create an order |
| GET | `/api/orders/{id}` | Get one order |
| GET | `/api/orders?page=&page_size=&merchant_id=` | List orders |

## Refunds

| Method | Path | Description |
|---|---|---|
| GET | `/api/refunds?status=&merchant_id=&start_date=&end_date=&sort_by=&sort_dir=` | List refunds with amount total |
| GET | `/api/refunds/{id}` | Refund detail with splits |

## Refund splits

| Method | Path | Description |
|---|---|---|
| GET | `/api/splits/refund/{refund_id}` | Cash / balance / coupon breakdown |

## Logistics

| Method | Path | Description |
|---|---|---|
| GET | `/api/logistics/order/{order_id}` | Latest logistics record |
| GET | `/api/logistics/order/{order_id}/history` | Full logistics history |
| POST | `/api/logistics` | Add a logistics record |

## Payments and payouts

| Method | Path | Description |
|---|---|---|
| POST | `/api/payments` | Record an order payment |
| POST | `/api/payments/payout` | Record a refund payout (see problem log) |
| GET | `/api/payouts?refund_id=&merchant_id=&start_date=&end_date=` | List payouts with amount total |
| GET | `/api/payouts/{id}` | One payout with its refund |
| GET | `/api/payouts/refund/{refund_id}` | All payouts for one refund |

## Ledger

| Method | Path | Description |
|---|---|---|
| GET | `/api/ledger?merchant_id=&refund_id=&payout_id=&kind=` | List ledger entries |
| GET | `/api/ledger/payout/{payout_id}` | Ledger entries for one payout |

## Settlement

| Method | Path | Description |
|---|---|---|
| GET | `/api/settlement/batches` | List settlement batches |
| GET | `/api/settlement/batches/{id}` | Batch summary (see problem log) |
| POST | `/api/settlement/batches/{id}/build` | (Re)build batch items from payouts |

## Risk

| Method | Path | Description |
|---|---|---|
| GET | `/api/risk/flags?status=&refund_id=` | List risk flags |
| POST | `/api/risk/flags` | Raise a risk flag |
| POST | `/api/risk/flags/{id}/clear` | Clear a risk flag |
| GET | `/api/risk/refund/{refund_id}` | Flags for one refund |

## Merchants

| Method | Path | Description |
|---|---|---|
| GET | `/api/merchants` | List merchant accounts |
| GET | `/api/merchants/{id}` | One merchant account |
| GET | `/api/merchants/{id}/statement` | Balance vs cumulative payouts |

## Tickets

| Method | Path | Description |
|---|---|---|
| POST | `/api/tickets` | Open a ticket |
| GET | `/api/tickets?status=&refund_id=` | List tickets |
| GET | `/api/tickets/{id}` | One ticket |
| PATCH | `/api/tickets/{id}` | Update status / assignee |

## Audit

| Method | Path | Description |
|---|---|---|
| POST | `/api/audit` | Log an event |
| GET | `/api/audit/refund/{refund_id}` | Events for one refund |
| GET | `/api/audit/payout/{payout_id}` | Events for one payout |

## Reconciliation

| Method | Path | Description |
|---|---|---|
| GET | `/api/reconciliation/run?start_date=&end_date=` | Full payout-vs-ledger reconciliation |

## Health

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | `{"status": "ok"}` |
