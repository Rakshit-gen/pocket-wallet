import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from wallet import Wallet, WalletError


class WalletTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        self.wallet = Wallet(self.path)
        self.source = self.wallet.write("create", {"name": "Everyday"})["id"]
        self.destination = self.wallet.write("create", {"name": "Savings"})["id"]
        self.wallet.write("deposit", {"destination": self.source, "amount_paise": 1000})

    def transfer(self, amount, key=None):
        return self.wallet.write("transfer", {
            "source": self.source, "destination": self.destination, "amount_paise": amount,
        }, key)

    def balances(self):
        return tuple(self.wallet.balance(account)["balance_paise"]
                     for account in (self.source, self.destination))

    def test_transfer_moves_the_exact_amount(self):
        receipt = self.transfer(301)
        self.assertEqual(self.balances(), (699, 301))
        self.assertEqual(self.wallet.overview()["activity"][0]["id"], receipt["id"])

    def test_insufficient_funds_preserve_balances_and_activity(self):
        before = self.wallet.overview()
        with self.assertRaisesRegex(WalletError, "insufficient funds"):
            self.transfer(1001)
        self.assertEqual(self.wallet.overview(), before)

    def test_concurrent_transfers_preserve_total_and_prevent_overdraft(self):
        workers = 12
        start = threading.Barrier(workers)

        def move_money(_):
            start.wait(timeout=5)
            try:
                self.transfer(100)
                return True
            except WalletError as error:
                self.assertEqual(str(error), "The sending account has insufficient funds.")
                return False

        with ThreadPoolExecutor(max_workers=workers) as pool:
            self.assertEqual(sum(pool.map(move_money, range(workers))), 10)
        self.assertEqual(self.balances(), (0, 1000))
        self.assertEqual(len(self.wallet.overview()["activity"]), 11)

    def test_receipt_and_balances_survive_reopen(self):
        receipt = self.transfer(301, "request-1")
        self.wallet = Wallet(self.path)
        self.assertEqual(self.transfer(301, "request-1"), receipt)
        with self.assertRaisesRegex(WalletError, "different request"):
            self.transfer(302, "request-1")
        self.assertEqual(self.balances(), (699, 301))
        self.assertEqual(len(self.wallet.overview()["activity"]), 2)

    def test_statement_pages_and_receipts(self):
        receipt = self.transfer(301)
        first = self.wallet.statement(self.source, limit=1)
        self.assertEqual(first["activity"][0]["change_paise"], -301)
        self.assertEqual(first["account"]["balance_paise"], 699)
        second = self.wallet.statement(self.source, before=first["next_before"], limit=1)
        self.assertEqual(second["activity"][0]["change_paise"], 1000)
        self.assertIsNone(second["next_before"])
        received = self.wallet.statement(self.destination)
        self.assertEqual([entry["change_paise"] for entry in received["activity"]], [301])
        self.assertEqual(self.wallet.receipt(receipt["id"])["destination_name"], "Savings")
        with self.assertRaisesRegex(WalletError, "Receipt not found"):
            self.wallet.receipt(999)


if __name__ == "__main__":
    unittest.main()
