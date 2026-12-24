# legacy · The old code the agent explores

`depot/` is Depot, a parcel shipping desk from 2011. The agents see only that folder, and they change only a temporary copy of it. So this note is for you, not for them.

| In `depot/` | What makes it hard |
| --- | --- |
| `shop/pricing.py` | `fee += 9` is there twice, and only one of them is wrong |
| `tests.py` | One of the four tests fails, because of that bug |
| `shop/compat.py` | Gives `shipping_fee` two more names |
| `shop/invoice.py`, `shop/labels.py`, `shop/nightly.py` | Call it under those names |
| `shop/nightly.py`, `shop/tax.py` | The nightly job changes the tax rate and never puts it back |
| `run.py`, `shop/labels.py` | The files a boilerplate agent must not change, and the pattern it copies |

**Remember:** don't fix anything here. The pages need the bug, and they change only their copy.
