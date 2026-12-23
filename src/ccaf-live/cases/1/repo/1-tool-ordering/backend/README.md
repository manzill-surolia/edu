# backend · The shop's pretend systems

| File | What it does |
| --- | --- |
| `store.py` | 3 customers, 3 orders and the list of refunds paid, in memory. `reset()` puts the starting data back |

| Customer | Name | Email | Order |
| --- | --- | --- | --- |
| C-101 | John Smith | john.smith@example.com | A-2001 Headphones $129.00 |
| C-102 | John Smith | jsmith.home@example.com | A-2002 Blender $64.00 |
| C-103 | Mei Tanaka | mei@example.com | A-2003 Kettle $38.50 |

`pay_refund()` pays whoever the call names, as the old system did. It checks the amount, not the person.

**Remember:** two customers share one name here, so a name can never stand for an identity.
