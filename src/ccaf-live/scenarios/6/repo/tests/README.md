# tests · One file per exam page

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_extract.py` | S6.1 | No tool call, no record; both schema designs give the same shape |
| `test_missing_values.py` | S6.2 | The open schema accepts every true answer; only an invoice needs a PO number |
| `test_few_shot.py` | S6.3 | One example per format, none is a test document, none contradicts the tool |
| `test_retry.py` | S6.4 | A missing value is not retried; a number changed to fit the sum is caught |
| `test_batch.py` | S6.5 | Results in any order reach their document; only failures are sent again; every record is checked before it is posted |
| `test_routing.py` | S6.6 | The weak segment has the higher threshold; an invoice is posted once; the whole path from document to ledger |

```bash
python -m unittest
```
