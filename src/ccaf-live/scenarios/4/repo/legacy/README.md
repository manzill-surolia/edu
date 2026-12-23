# legacy · The old code the agent explores

`depot/` is Depot, a parcel shipping desk from 2011. The agents see only that folder, and they change only a temporary copy of it. So this note is for you, not for them.

| In `depot/` | What makes it hard | Exam page |
| --- | --- | --- |
| `shop/pricing.py` | `fee += 9` is there twice, and only one of them is wrong | S4.1 |
| `tests.py` | One of the four tests fails, because of that bug | S4.1 |
| `shop/compat.py` | Gives `shipping_fee` two more names | S4.2, S4.4 |
| `shop/invoice.py`, `shop/labels.py`, `shop/nightly.py` | Call it under those names | S4.2, S4.4 |
| `shop/nightly.py`, `shop/tax.py` | The nightly job changes the tax rate and never puts it back | S4.5 |
| `run.py`, `shop/labels.py` | The files a boilerplate agent must not change, and the pattern it copies | S4.6 |

**Remember:** don't fix anything here. The pages need the bug, and they change only their copy.
