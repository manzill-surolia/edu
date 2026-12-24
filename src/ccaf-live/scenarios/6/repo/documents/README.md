# documents · What arrives by email or from the scanner

`reader.py` reads a document by its id, which is the file's name in `inbox/` without `.txt`. All documents are invented.

| Document | What makes it hard | Used by (program) |
| --- | --- | --- |
| `KB-2041` | Nothing: a table with a VAT line | extract, few_shot, retry, nightly, routing |
| `KB-2041-resent` | The same invoice, emailed again a week later | routing |
| `HH-005518` | A till receipt that prints `$` and not which dollar | extract, missing_values, few_shot, nightly |
| `TW-1128` | An invoice written as an email, amounts inside a sentence | few_shot, nightly |
| `BS-440` | Looks like an invoice, but is a pro forma | missing_values |
| `FP-118` | Prints a goods total and an invoice total | retry, nightly, routing |
| `GS-77` | Ordered by phone: there never was a PO number | retry, nightly |
| `OT-530` | The supplier's own sum is wrong: 168 + 20 is not 198 | retry, routing |
| `MS-900` | Two pages, with a page break (form feed) between them | nightly |
| `MC-2198` | Nothing: a clean cafe receipt | routing |
| `MC-2207` | A faded receipt: the scanner read a digit as `B` | routing |

**Remember:** the right answers are in `evals/labels.json`. Never "fix" a document to make a record fit.
