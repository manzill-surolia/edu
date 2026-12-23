# validation · What a schema can't see

| File | Exam page | What it does |
| --- | --- | --- |
| `rules.py` | S6.4 | Checks sums, amounts and dates, and whether a missing value is in the document at all |
| `retry.py` | S6.4 | Sends the document, the failed record and the exact errors; stops when that can't help. S6.5 and S6.6 run it too |

| What went wrong | Example | Retry? |
| --- | --- | --- |
| Misread value | The goods total taken as the invoice total | Yes, with the numbers that don't add up |
| Wrong format | A date as `12 Dec 2026` (the schema here has no `"format": "date"`) | Yes |
| Not in the document | An invoice without a PO number, ordered by phone | No: a person fills the gap |
| The document itself is wrong | 168 + 20 printed as 198 | Once. The same errors twice: a person decides |

**Remember:** retry what Claude misread, never what the document doesn't say.
