# review · Who looks at which record

| File | Exam page | What it does |
| --- | --- | --- |
| `routing.py` | S6.6 | `process()`: the one path every document takes. The router sends each checked record to the ledger or to a person, and keeps a sample |
| `calibration.py` | S6.6 | Works out a threshold for each document type and field |
| `review_log.csv` | | Values people have checked: confidence given, right or wrong (invented) |

| Goes to a person | Goes to the ledger |
| --- | --- |
| A check of S6.4 still fails, however sure Claude is | All checks passed, some after a retry |
| Confidence below this segment's threshold | Every gated field is at or above its threshold |
| Vendor, number or total is null, or the currency is unclear or other | 1 in 10 of each type goes in `samples`, for a person to compare with the source |

What people find in the queue and in the sample belongs in `review_log.csv`. The next thresholds are worked out from it.

**Remember:** a confidence number means nothing until you have compared it with checked data, per type and field.
