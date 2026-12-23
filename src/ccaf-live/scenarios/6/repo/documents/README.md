# documents · What arrives by email or from the scanner

`reader.py` reads a document by its id, which is the file's name in `inbox/` without `.txt`. All documents are invented.

| Document | What makes it hard | Used by |
| --- | --- | --- |
| `KB-2041` | Nothing: a table with a VAT line | S6.1, S6.3 to S6.6 |
| `KB-2041-resent` | The same invoice, emailed again a week later | S6.6 |
| `HH-005518` | A till receipt that prints `$` and not which dollar | S6.1, S6.2, S6.3, S6.5 |
| `TW-1128` | An invoice written as an email, amounts inside a sentence | S6.3, S6.5 |
| `BS-440` | Looks like an invoice, but is a pro forma | S6.2 |
| `FP-118` | Prints a goods total and an invoice total | S6.4 to S6.6 |
| `GS-77` | Ordered by phone: there never was a PO number | S6.4, S6.5 |
| `OT-530` | The supplier's own sum is wrong: 168 + 20 is not 198 | S6.4, S6.6 |
| `MS-900` | Two pages, with a page break (form feed) between them | S6.5 |
| `MC-2198` | Nothing: a clean cafe receipt | S6.6 |
| `MC-2207` | A faded receipt: the scanner read a digit as `B` | S6.6 |

**Remember:** the right answers are in `evals/labels.json`. Never "fix" a document to make a record fit.
