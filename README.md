# Pocket Wallet

Create named accounts, deposit funds, and move money between accounts. The dashboard shows each balance and the latest 50 payments, with filters for deposits and transfers. Open an account statement to see signed amounts, page through older payments, and download a CSV. Open a payment to see its receipt.

See the [short usage guide](GUIDE.md) for a walkthrough and the hosted demo.

## Run locally

Run `python3 app.py` with Python 3.9+ and open <http://127.0.0.1:8000>. The wallet starts empty. Create two accounts, deposit into one, then try transferring between them.

Run `python3 -m unittest -v` to check successful and refused transfers, concurrent spending, and safe retries after reopening the database.

SQLite saves data to `wallet.sqlite3` beside the app. Use `--db /path/to/wallet.sqlite3` to select a different database or `--port 8080` to change the port. The service binds to loopback and assumes a single trusted local operator.

## HTTP API

| Method and path | JSON body or result |
| --- | --- |
| `POST /api/accounts` | `{"name":"Everyday"}` |
| `POST /api/deposits` | `{"destination":"account-id","amount_paise":25000}` |
| `POST /api/transfers` | `{"source":"from-id","destination":"to-id","amount_paise":12550}` |
| `GET /api/accounts/{id}` | Account name, ID, and `balance_paise` |
| `GET /api/accounts/{id}/statement` | Signed movements for this account, newest first. Optional `limit` (1–100) and `before` cursor. Pass `next_before` back to load older movements. |
| `GET /api/accounts/{id}/statement.csv` | Full statement download with amounts in paise |
| `GET /api/receipts/{id}` | Posted payment with its timestamp and account names |
| `GET /api/overview` | Accounts and recent payments in one consistent snapshot |

Send `Content-Type: application/json` on writes. A transfer with insufficient funds returns HTTP 409 and leaves both balances and the activity history unchanged. Successful writes return HTTP 201. An optional `Idempotency-Key` header replays the original successful response for the same operation and JSON body. Using that key for a different write returns HTTP 409. Generate a fresh key for each intended write.

See [the decisions log](DECISIONS.md) for the tradeoffs and one thing I’d change.
