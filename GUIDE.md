# Use Pocket Wallet

Open the [live demo](https://pocket-wallet-rakshit.onrender.com/) or run `python3 app.py` from the repo and visit <http://127.0.0.1:8000>.

1. Choose **New account** and create two accounts, such as Everyday and Savings.
2. Choose **Deposit**, select Everyday, and enter `125.50`. The form accepts rupees with up to two decimal places.
3. Choose **Transfer**, send `25.25` from Everyday to Savings, and check the balances. If you started with empty accounts, they’ll show ₹100.25 and ₹25.25. A transfer for more than the sender holds is refused.
4. Select **Statement** beside an account to see its incoming and outgoing payments. Use **Load older** when there are more entries, or **Download CSV** for the full account history. CSV amounts are in paise.
5. Select any payment in recent activity or a statement to open its receipt.

Use sample data in the shared demo. Demo records can reset when the host restarts or redeploys. Run locally to keep your own data in SQLite across restarts.
