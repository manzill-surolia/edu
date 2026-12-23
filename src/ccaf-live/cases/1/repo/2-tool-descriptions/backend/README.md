# backend · The shop's pretend order system

| File | What it does |
| --- | --- |
| `store.py` | 2 customers and 31 orders in memory; "today" is always 15 June 2026, so every run is the same |

| Customer | Orders | |
| --- | --- | --- |
| C-999 | 30, one every 15 days | 25 of them in the last 12 months. The newest, O-13072, is still on its way |
| C-500 | 1 (O-13050) | To test that C-999 can't read another customer's order |

| Function | Returns |
| --- | --- |
| `one_order()` | One full record: date, status, items, total, tracking number |
| `order_history()` | Many short records: number, date, status, total. No items and no tracking number |

**Remember:** the long list isn't only bigger. It doesn't hold what a "where is my order" question needs.
