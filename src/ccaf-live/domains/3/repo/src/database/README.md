# src/database · Every query of the shop

| File | Exam page | What it does |
| --- | --- | --- |
| `CLAUDE.md` | D3.1 | What holds only in this folder. It imports `docs/migrations.md` |
| `repository.py` | | The base class: a connection and `transaction()` |
| `orders.py` | | Orders. A new order and the stock change together, or not at all |
| `stock.py` | | How many copies the warehouse has |
| `migrations/` | | One number, two files: `.up.sql` makes the change, `.down.sql` takes it back |

**Remember:** a query belongs in one of these classes. A handler calls a method and never sees SQL.
