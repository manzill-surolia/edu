# stock · The code under review: a shop's stock tracking module

14 small files, all changed by one pull request. The numbers are their order in the diff.

| | File | What it does | Bug on purpose |
| --- | --- | --- | --- |
| 1 | `adjustments.py` | Corrects a level after a count | The sign is the wrong way round |
| 2 | `alerts.py` | Products at or below their minimum | Leaves out those exactly at the minimum |
| 3 | `audit.py` | Who changed the stock, and why | |
| 4 | `barcodes.py` | Checks an EAN-13 barcode | |
| 5 | `counting.py` | Enters all counts of one evening | |
| 6 | `levels.py` | Units on the shelf | |
| 7 | `orders.py` | Keeps the units of an order | With file 10: waits for an error that never comes |
| 8 | `receiving.py` | Puts a delivery on the shelf | A quantity of 0 counts as 1. With file 13: takes cases for units |
| 9 | `reports.py` | The stock list of the morning | |
| 10 | `reservations.py` | Units that belong to an order | The last free units can't be reserved |
| 11 | `restock.py` | What to order | |
| 12 | `returns.py` | Products that customers send back | A quantity of 0 counts as 1: the same line as in file 8 |
| 13 | `suppliers.py` | Signed delivery messages | A message without a signature is accepted |
| 14 | `transfers.py` | Units for another warehouse | |

Open `orders.py` alone, then `reservations.py` alone. Each looks right. The bug is that `reserve()` used to raise
`OutOfStock` and now returns `False`, and `place()` was not told.

**Remember:** don't fix these files. `evals/labels.json` and the tests need every bug where it is.
