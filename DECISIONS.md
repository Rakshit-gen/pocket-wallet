# Decisions log

- I keep amounts in paise. When someone enters ₹125.50, the browser sends 12,550. That makes the amount easy to read on screen and exact in the database.
- I chose SQLite because I wanted to close the app and come back to the same balances. I take the write lock before checking the sender’s balance, then save both balance changes and the activity entry together. Two requests spending from the same account take turns.
- I save the receipt alongside the payment. If the browser loses the response and retries with the same key, it gets the original receipt. A refused request can be tried again after the sending account has been funded.
- I put the total, account balances, and recent payments on one page. After a transfer I want to see where the money went without having to open a different screen.

- I kept statements and receipts on the same activity table. The same transfer appears as money out in one account and money in on the other. Older pages use the last payment ID so incoming payments don’t shift the next page.

## One thing I’d change

I’d make the activity entries the source of truth and derive or reconcile balances from them. Keeping explicit balances made this version easy to read, but a ledger with paired entries would give me a better audit trail as the wallet grows.
