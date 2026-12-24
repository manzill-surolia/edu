# documents · Eight claims from three sources

| File or folder | What it holds |
| --- | --- |
| `digital/` | Claims filled in online and saved as a PDF. The date field is `claimDate`, in ISO format |
| `scanned/` | Paper forms from the scanner. The date field is `claim_date`, with slashes |
| `legacy/` | Old claim cards, photographed. The date field is `date_claimed`, with the month as a word or with slashes |
| `labels.json` | The claim date a person read in each form. `null` means the form doesn't settle it |
| `reader.py` | Reads the claims as text, and the labels |

The forms are text files here. A real project would send the PDF or the photo itself: Claude reads both. But the check in
`validation/` looks for each value in the form's text. So for a photo you need its text too, for example from OCR.

All claims are invented, and all of them are valid claims. What differs is how each one gives its date:

| Claim | The form prints | A person reads | What makes it hard |
| --- | --- | --- | --- |
| `CLM-1001` | `2024-01-15` | 2024-01-15 | Nothing |
| `CLM-1002` | no claim date, but an incident date | null | The wrong date is close by |
| `CLM-2001` | `01/15/2024` | 2024-01-15 | US format |
| `CLM-2002` | `03/04/2024` | null | March 4 or April 3: the form doesn't say |
| `CLM-2003` | `(MM/DD/YYYY) 03/04/2024` | 2024-03-04 | The same text, but this form prints the order |
| `CLM-2004` | `15/01/2024` | 2024-01-15 | Day first, and the amount is in euros |
| `CLM-3001` | `Jan 15, 2024` | 2024-01-15 | The month is a word, and the amount is missing |
| `CLM-3002` | `05/06/2024` | null | May 6 or June 5: the card doesn't say |

The eight were picked because they are hard, so the share that fails here is not the case study's 23%.

**Remember:** never change a form to make a record fit. The label says what a person can read, not what we would like.
