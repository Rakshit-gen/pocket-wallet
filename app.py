"""Run with python3 app.py."""

import argparse
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from wallet import Wallet, WalletError

ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/ui.js": ("ui.js", "text/javascript"),
}
WRITES = {"/api/accounts": "create", "/api/deposits": "deposit", "/api/transfers": "transfer"}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def json(self, status, data):
        self.reply(status, json.dumps(data).encode())

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ASSETS:
            file, kind = ASSETS[path]
            return self.reply(200, (ROOT / "static" / file).read_bytes(), kind)
        self.respond(lambda: self.read_api(path))

    def read_api(self, path):
        if path == "/api/overview":
            return 200, self.server.wallet.overview()
        if path.startswith("/api/accounts/"):
            return 200, self.server.wallet.balance(path.removeprefix("/api/accounts/"))
        raise WalletError("Page not found.", 404)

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
            status, data = operation()
        except WalletError as error:
            status, data = error.status, {"error": str(error)}
        except sqlite3.OperationalError:
            self.log_error("SQLite operation failed")
            status, data = 503, {"error": "The wallet is temporarily unavailable. Try again."}
        self.json(status, data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=ROOT / "wallet.sqlite3")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.wallet = Wallet(args.db)
        print(f"Pocket Wallet is open at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
