# tests · One file per exam page

| File | The rule it holds |
| --- | --- |
| `test_extract.py` | Gaps may be null, an invented value is caught, `1,204` is found as 1204, a cut-off reply is no record |
| `test_retry.py` | The retry carries the exact error; an absent value gets one retry, then a person; there is no month 13 |
| `test_few_shot.py` | The examples cover every format, none of them is a test paper, and a value that came back null is reported |
| `test_batch.py` | Results go by `custom_id`, only failures go again, a record that breaks a rule goes to a person, the deadline picks the API |
| `test_routing.py` | Confidently wrong means no threshold, so a person checks; the sample covers every segment |

```bash
python -m unittest
```
