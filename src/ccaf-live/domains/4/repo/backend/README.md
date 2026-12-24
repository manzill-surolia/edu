# backend · Oakrow's pretend systems and data

| File | What it does |
| --- | --- |
| `store.py` | What the desks have done: comments on pull requests, the pay list, booked receipts, what the checks found, and work handed to a person. `reset()` empties it |
| `changes.py` | Reads the pull requests. `numbered()` writes the line numbers beside the code |
| `decisions.py` | What the team decided about the lines of PR-61 to PR-68: a problem, with its level, or not, with the reason |
| `pull_requests/` | Eight changes to paydesk, the program that pays the suppliers, as git writes them. Claude wrote PR-68, and `68-author.txt` is its own report about it |
| `invoices.py` | The documents that came in, their layout, what a person read in each, which two are no invoice, and who pays what when an invoice is for two shops |
| `invoices/` | Eleven documents as text files. Three of them are one invoice, HP-4417 |
| `questions.py` | Four questions from the office, and the tool that a person would use first |
| `workloads.py` | A made-up month: each kind of work, when its result is needed, and how much text goes in and out |
| `read_again.py` | What people counted when they did Claude's work again: values of 1,000 invoices, checks of findings, and samples of three months |

| Pull request | Problems in it | Level | Dismissed comments |
| --- | --- | --- | --- |
| PR-61 pay run | The last invoice is never paid; a credit note vanishes without a word | high, high | a name |
| PR-62 supplier search | The name becomes part of the SQL text; the database is never closed | high, medium | order of the imports, no docstring |
| PR-63 payment note | The note leaves 3 days late; no email address, no note, no word | medium, medium | a clumsy comment |
| PR-64 security notes | Account numbers lie in `exports/` as plain text | high | a defence, a piece of advice |
| PR-65 usage chart | Payment notes are missing from the chart | low | type hints, money as a float |
| PR-66 open list | none | | two short names |
| PR-67 bank balance | The evening check stops and nobody knows; no answer from the bank counts as enough money | medium, high | two functions without a `try` whose caller tells the office |
| PR-68 whole cents | Nine files. Inside one file: two loops leave out an invoice, a cent gets lost, a refused refund is shown as paid, the seventh day is missing. Between two files: a refund asks in dollars for a limit in cents, and an invoice can be paid twice | high, one medium | an error that `window.py` catches |

PR-61, PR-63 and PR-65 hold the same kind of line: an `if` without an `else`, and the other case disappears. In the pay run
that is money, in the payment note a mail, in the chart a count.

PR-61 to PR-67 change one file each. PR-68 is there to show what happens when a change has many.

`COMMENTS` holds a list for every pull request that was reviewed. An empty list means "nothing to say". A pull request that
isn't in it was not reviewed to the end, or what was found in it still waits for a person. `HANDOVERS` says which.

| Document | Layout | Date | To pay | What is hard |
| --- | --- | --- | --- | --- |
| HP-4417-pdf | a label on every value | 2026-03-13 | $1,250.00 | nothing |
| HP-4417-scan | the same invoice, scanned | 2026-03-13 | $1,250.00 | `Mar l3, 2O26` |
| HP-4417-mail | the same invoice, in a mail | 2026-03-13 | $1,250.00 | four dates in one text |
| NL-0912 | 04.03.2026 and 930,00 | 2026-03-04 | $930.00 | the day comes before the month |
| QC-77 | a courier's slip | 2026-03-17 | $40.00 | the total is $60.00, but a deposit is paid already |
| LC-310 | a table, tax number but no order number | 2026-03-18 | $412.00 | the total says $421.00, the lines come to $412.00 |
| CH-5521 | a till receipt | 2026-03-16 | nothing | it looks like a bill, but the shop paid at the till |
| HP-ST-03 | a statement of account | 2026-03-31 | nothing | it asks for $1,250.00, the sum of HP-4417, which came in before |
| BF-61 | an invoice in a mail | 2026-03-20 | $133.00 | three amounts in one sentence, no table |
| BL-2204 | two pages, for two shops | 2026-03-31 | $456.00 | a credit on page 2 doesn't say which shop's delivery it is for |
| PF-9060 | three pages, one total | 2026-03-30 | $630.00 | a page alone has no total or no date |

`PAY_LIST` holds every invoice once. `put_on_list()` adds a new one, drops a copy, and says "differs" when a record is most
likely an invoice that is on the list with another value. That one goes to a person. `RECEIPTS` holds what a shop has paid
already: it is for the books, never for the pay list. `CHECKS` holds what was wrong with a first answer, by pattern, and if a
retry repaired it.

**Remember:** without the decisions of people, nobody can say if a review is good. Fewer comments prove nothing.
