# src · The bookshop

The app that the team builds: web pages in TypeScript with React, an API in Python, a PostgreSQL database. The programs of this
project read these files, and what Claude changes is a copy in memory. None of them starts the shop.

| Folder | What it holds |
| --- | --- |
| `components/` | `BuyButton.tsx`: puts a book into the basket. `NewBadge.tsx`: marks a new book |
| `checkout/` | `AddressForm.tsx`: where the parcel goes. `DeliveryDay.tsx`: on which day it comes. `payment/`: the card, the postcode and the gift card |
| `orders/` | A customer's orders: one order, the heading of a month, how long a book can come back |
| `shared/` | What the pages share: `basket.ts` calls the API, `dates.ts` writes a day, `warehouse.ts` knows when a parcel leaves |
| `signin/` | The old sign-in: the token, the session, a new password, wrong tries. Only one of its functions has a test |
| `api/` | Handlers, webhooks, the client of the payment provider, the check of a refund, the error reply |
| `database/` | The repository classes, the migrations, and a CLAUDE.md for this folder |

To run the shop's own tests, you need its packages:

```bash
npm install
npm test
pip install -r src/api/requirements.txt
python -m pytest src/api
```

Some of this code has a known problem on purpose. `backend/store.py` has the tickets and the bugs, and `planning/` and `refine/` work on
them.

**Remember:** a test sits next to the code it tests. That is why the rule for tests goes by the file's name, not by its folder.
