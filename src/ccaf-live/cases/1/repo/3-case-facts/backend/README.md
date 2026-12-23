# backend · The shop's pretend systems

| File | What it does |
| --- | --- |
| `store.py` | 2 customers, 2 orders with their card charges, the refunds paid and the tickets opened, in memory. `reset()` puts the starting data back |

| Order | Customer | Order total | Charged to the card | Status at the start |
| --- | --- | --- | --- | --- |
| O-12345 Desk | John, C-12345 | $299.50 ($47.50 of it is tax) | $347.00: tax was added twice | shipped, 5 days late, no tracking number |
| O-12346 Desk lamp | Mei, C-12346 | $47.60 | $47.60: right | shipped, on time |

Two things happen here that a real case has too:

- `work_tickets()` is a person at the shipping desk. Between two messages they add the tracking number, and the order goes from "shipped" to "in transit".
- `reset(outage="billing")` makes the first billing check fail with "The billing system did not answer".

**Remember:** the systems change while the conversation goes on. A status in an old message is only what it was.
