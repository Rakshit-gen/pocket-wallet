"""SQLite persistence for the wallet. Amounts are integer paise."""

import json
import sqlite3
from contextlib import closing
from uuid import uuid4

MAX_PAISE = 999_999_999_999
ACTIVITY_SELECT = """
    SELECT activity.*, s.name AS source_name, d.name AS destination_name
    FROM activity
    LEFT JOIN accounts s ON s.id = source
    JOIN accounts d ON d.id = destination
"""


class WalletError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Wallet:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db:
            db.executescript(f"""
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    balance_paise INTEGER NOT NULL DEFAULT 0
                        CHECK(balance_paise BETWEEN 0 AND {MAX_PAISE})
                );
                CREATE TABLE IF NOT EXISTS activity (
                    id INTEGER PRIMARY KEY,
                    source TEXT REFERENCES accounts(id),
                    destination TEXT NOT NULL REFERENCES accounts(id),
                    amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
                    created_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                );
                CREATE INDEX IF NOT EXISTS activity_source ON activity(source, id);
                CREATE INDEX IF NOT EXISTS activity_destination ON activity(destination, id);
                CREATE TABLE IF NOT EXISTS requests (
                    key TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    response TEXT NOT NULL
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    @staticmethod
    def account(db, account_id):
        row = db.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise WalletError("Account not found.", 404)
        return dict(row)

    def balance(self, account_id):
        with closing(self.connect()) as db:
            return self.account(db, account_id)

    def overview(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            return {
                "accounts": [dict(row) for row in db.execute(
                    "SELECT * FROM accounts ORDER BY rowid"
                )],
                "activity": [dict(row) for row in db.execute(
                    ACTIVITY_SELECT + " ORDER BY activity.id DESC LIMIT 50"
                )],
            }

    def receipt(self, receipt_id):
        with closing(self.connect()) as db:
            row = db.execute(ACTIVITY_SELECT + " WHERE activity.id = ?", (receipt_id,)).fetchone()
            if row is None:
                raise WalletError("Receipt not found.", 404)
            return dict(row)

    def statement(self, account_id, before=None, limit=50):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            account = self.account(db, account_id)
            query = ACTIVITY_SELECT + " WHERE (source = ? OR destination = ?)"
            params = [account_id, account_id]
            if before is not None:
                query += " AND activity.id < ?"
                params.append(before)
            query += " ORDER BY activity.id DESC"
            if limit is not None:
                query += " LIMIT ?"
                params.append(limit + 1)
            entries = [dict(row) for row in db.execute(query, params)]
            for entry in entries:
                entry["change_paise"] = (-1 if entry["source"] == account_id else 1) * entry["amount_paise"]
            next_before = None
            if limit is not None and len(entries) > limit:
                entries.pop()
                next_before = entries[-1]["id"]
            return {"account": account, "activity": entries, "next_before": next_before}

    def write(self, action, payload, key=None):
        if key is not None and (not key.strip() or len(key) > 128):
            raise WalletError("Use an idempotency key of 1 to 128 characters.")
        fingerprint = json.dumps([action, payload], sort_keys=True)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if key is not None:
                prior = db.execute("SELECT * FROM requests WHERE key = ?", (key,)).fetchone()
                if prior:
                    if prior["fingerprint"] != fingerprint:
                        raise WalletError("This idempotency key was used for a different request.", 409)
                    return json.loads(prior["response"])
            result = self.apply(db, action, payload)
            if key is not None:
                db.execute("INSERT INTO requests VALUES (?, ?, ?)",
                           (key, fingerprint, json.dumps(result)))
            return result

    def apply(self, db, action, payload):
        if action == "create":
            name = payload.get("name")
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
                raise WalletError("Enter an account name of 1 to 40 characters.")
            account_id = uuid4().hex
            db.execute("INSERT INTO accounts (id, name) VALUES (?, ?)", (account_id, name.strip()))
            return self.account(db, account_id)

        amount = payload.get("amount_paise")
        if type(amount) is not int or not 1 <= amount <= MAX_PAISE:
            raise WalletError(f"Enter an amount between 1 and {MAX_PAISE} paise.")
        destination = payload.get("destination")
        source = payload.get("source") if action == "transfer" else None
        if not isinstance(destination, str) or (action == "transfer" and not isinstance(source, str)):
            raise WalletError("Choose the accounts for this payment.")
        if source == destination:
            raise WalletError("Choose two different accounts.")

        recipient = self.account(db, destination)
        if source is not None:
            sender = self.account(db, source)
            if sender["balance_paise"] < amount:
                raise WalletError("The sending account has insufficient funds.", 409)
        if recipient["balance_paise"] + amount > MAX_PAISE:
            raise WalletError("This payment would exceed the receiving account’s balance limit.", 409)

        if source is not None:
            db.execute("UPDATE accounts SET balance_paise = balance_paise - ? WHERE id = ?",
                       (amount, source))
        db.execute("UPDATE accounts SET balance_paise = balance_paise + ? WHERE id = ?",
                   (amount, destination))
        entry = db.execute(
            "INSERT INTO activity (source, destination, amount_paise) VALUES (?, ?, ?)",
            (source, destination, amount),
        )
        return {"id": entry.lastrowid, "source": source, "destination": destination,
                "amount_paise": amount}
