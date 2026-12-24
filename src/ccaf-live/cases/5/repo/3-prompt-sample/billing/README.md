# billing · The code that needs tests

| File | What it does |
| --- | --- |
| `records.py` | `User`, `Order`, `Invoice` |
| `login.py` | `login()`: a token for the right password |
| `refunds.py` | `refund()`: a part of an invoice goes back |
| `payments.py` | `pay()`: marks an invoice as paid |
| `reports.py` | `orders_of_day()`: the orders for the daily report |
| `journal.py` | `book()`: the line for the bookkeeping |
| `tests/` | `fixtures.py` makes a user, an order or an invoice in one call. `test_everyday.py` has the six tests that exist: the normal case of each function |

This is the code **before** the pull requests. It is right on a normal day and wrong in one case each:

| Function | What it gets wrong | The pull request |
| --- | --- | --- |
| `login()` | You can guess as often as you like | locks the account at a limit |
| `refund()` | 33.326667 euros | rounds |
| `pay()` | Takes the money twice | refuses a second payment |
| `orders_of_day()` | An order late in the evening is in the report of the wrong day | uses the day of the office |
| `book()` | Books a refund as a sale | looks at the sign |

**Remember:** the existing tests pass with all of these mistakes. A new test is worth something when it doesn't.
