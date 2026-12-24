# src/checkout · Where the customer pays

| File or folder | What it does |
| --- | --- |
| `AddressForm.tsx` | Asks where the parcel goes, and takes only a postcode with five digits |
| `DeliveryDay.tsx` | Says on which day the parcel comes. Without a day it crashes: ticket QB-251 |
| `payment/` | `PaymentForm.tsx`, the checks of the payment, and `state.ts`, the state that they share: ticket QB-252 |

The checks in `payment/` don't call each other. They write into one object, and the next one reads it:

| Value in `state.ts` | Written in | Read in |
| --- | --- | --- |
| `cardOk` | `card.ts`, `gift-card.ts` | `postcode.ts`, `problem.ts` |
| `cardType` | `card.ts` | `postcode.ts` |
| `postcodeOk` | `postcode.ts` | `problem.ts` |
| `openCents` | `PaymentForm.tsx`, `gift-card.ts` | `gift-card.ts` |

So `card.ts` looks as if you could change it alone, and you can't. `planning/start_a_ticket.py` shows what happens.

**Remember:** before you change a file, ask who reads what it writes.
