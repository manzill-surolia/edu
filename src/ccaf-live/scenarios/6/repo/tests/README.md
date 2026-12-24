# tests · One file per exam page

| File | The rule it holds |
| --- | --- |
| `test_extract.py` | No tool call, no record; both schema designs give the same shape |
| `test_missing_values.py` | The open schema accepts every true answer; only an invoice needs a PO number |
| `test_few_shot.py` | One example per format, none is a test document, none contradicts the tool |
| `test_retry.py` | A missing value is not retried; a number changed to fit the sum is caught |
| `test_batch.py` | Results in any order reach their document; only failures are sent again; every record is checked before it is posted |
| `test_routing.py` | The weak segment has the higher threshold; an invoice is posted once; the whole path from document to ledger |

```bash
python -m unittest
```
