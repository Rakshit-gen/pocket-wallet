import csv
import io
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from app import Handler
from wallet import Wallet


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class WalletHTTPTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        self.addCleanup(self.server.server_close)
        self.server.wallet = Wallet(Path(folder.name) / "test.sqlite3")
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def send(self, method, path, body=None, key=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            headers = {"Content-Type": "application/json"} if body is not None else {}
            if key is not None:
                headers["Idempotency-Key"] = key
            connection.request(method, path, json.dumps(body) if body is not None else None, headers)
            response = connection.getresponse()
            content = response.read().decode()
            if response.headers.get_content_type() == "application/json":
                content = json.loads(content)
            return response.status, response.headers, content
        finally:
            connection.close()

    def test_payment_lifecycle(self):
        def post(path, data, key=None, expected=201):
            status, _, result = self.send("POST", "/api/" + path, data, key)
            self.assertEqual(status, expected, result)
            return result

        sender = post("accounts", {"name": "Everyday"})["id"]
        recipient = post("accounts", {"name": "Savings"})["id"]
        post("deposits", {"destination": sender, "amount_paise": 12550})
        transfer = {"source": sender, "destination": recipient, "amount_paise": 2525}
        receipt = post("transfers", transfer, "payment-1")
        self.assertEqual(post("transfers", transfer, "payment-1"), receipt)
        post("transfers", dict(transfer, amount_paise=10026), expected=409)
        post("transfers", dict(transfer, amount_paise=1), "payment-1", expected=409)

        account_path = "/api/accounts/" + sender
        status, _, balance = self.send("GET", account_path)
        self.assertEqual((status, balance["balance_paise"]), (200, 10025))
        status, _, statement = self.send("GET", account_path + "/statement?limit=1")
        self.assertEqual((status, statement["activity"][0]["change_paise"]), (200, -2525))
        status, _, older = self.send("GET", account_path + "/statement?before=" + str(statement["next_before"]))
        self.assertEqual((status, older["activity"][0]["change_paise"]), (200, 12550))
        self.assertIsNone(older["next_before"])
        self.assertEqual(self.send("GET", account_path + "/statement?limit=0")[0], 400)

        status, headers, export = self.send("GET", account_path + "/statement.csv")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "text/csv")
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertEqual([row["change_paise"] for row in csv.DictReader(io.StringIO(export))], ["-2525", "12550"])

        status, _, payment = self.send("GET", "/api/receipts/" + str(receipt["id"]))
        self.assertEqual((status, payment["destination_name"]), (200, "Savings"))
        self.assertEqual(self.send("GET", "/api/receipts/999")[0], 404)
