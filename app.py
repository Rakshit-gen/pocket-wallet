"""Run with python3 app.py."""

import argparse
import csv
import io
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from wallet import Wallet, WalletError

ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/ui.js": ("ui.js", "text/javascript"),
}
WRITES = {"/api/accounts": "create", "/api/deposits": "deposit", "/api/transfers": "transfer"}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, kind="application/json", attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(body)

    def json(self, status, data):
        self.reply(status, json.dumps(data).encode())

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ASSETS:
            file, kind = ASSETS[url.path]
            return self.reply(200, (ROOT / "static" / file).read_bytes(), kind)
        self.respond(lambda: self.read_api(url))

    def read_api(self, url):
        wallet = self.server.wallet
        if url.path == "/api/overview":
            return 200, wallet.overview()
        route = url.path.strip("/").split("/")
        if route[:2] == ["api", "receipts"] and len(route) == 3:
            return 200, wallet.receipt(self.positive_integer(route[2], "receipt ID"))
        if route[:2] == ["api", "accounts"] and len(route) >= 3:
            account_id = route[2]
            if len(route) == 3:
                return 200, wallet.balance(account_id)
            if route[3:] == ["statement"]:
                query = parse_qs(url.query, keep_blank_values=True)
                before = self.positive_integer(query["before"][0], "cursor") if "before" in query else None
                limit = self.positive_integer(query.get("limit", ["50"])[0], "limit", 100)
                return 200, wallet.statement(account_id, before, limit)
            if route[3:] == ["statement.csv"]:
                entries = wallet.statement(account_id, limit=None)["activity"]
                output = io.StringIO(newline="")
                writer = csv.writer(output)
                columns = ("id", "created_at", "source", "destination", "change_paise")
                writer.writerow(columns)
                writer.writerows([entry[column] for column in columns] for entry in entries)
                return 200, output.getvalue().encode(), "text/csv", "wallet-statement.csv"
        raise WalletError("Page not found.", 404)

    @staticmethod
    def positive_integer(value, label, maximum=2**63 - 1):
        if not value.isascii() or not value.isdecimal() or len(value) > 19:
            raise WalletError(f"Invalid {label}.")
        number = int(value)
        if not 1 <= number <= maximum:
            raise WalletError(f"Invalid {label}.")
        return number

    def do_POST(self):
        self.respond(self.write_api)

    def write_api(self):
        action = WRITES.get(urlsplit(self.path).path)
        if action is None:
            raise WalletError("Page not found.", 404)
        if self.headers.get_content_type() != "application/json":
            raise WalletError("Send a JSON request.", 415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise WalletError("Request body must be between 1 and 8192 bytes.")
            payload = json.loads(self.rfile.read(length))
        except (ValueError, RecursionError):
            raise WalletError("Invalid JSON request.") from None
        if not isinstance(payload, dict):
            raise WalletError("Send a JSON object.")
        return 201, self.server.wallet.write(action, payload, self.headers.get("Idempotency-Key"))

    def respond(self, operation):
        try:
            result = operation()
            if len(result) == 4:
                return self.reply(*result)
            status, data = result
        except WalletError as error:
            status, data = error.status, {"error": str(error)}
        except sqlite3.OperationalError:
            self.log_error("SQLite operation failed")
            status, data = 503, {"error": "The wallet is temporarily unavailable. Try again."}
        self.json(status, data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=os.environ.get("PORT", "8000"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--db", type=Path, default=ROOT / "wallet.sqlite3")
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        server.wallet = Wallet(args.db)
        print(f"Pocket Wallet is open at http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
