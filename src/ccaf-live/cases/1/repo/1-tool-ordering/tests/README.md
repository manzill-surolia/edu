# tests · The rule this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_verify_first.py` | C1.1 | A refund or order look-up before verification is denied; a name verifies nobody; a verified customer gets only their own order; without the hook the wrong customer is paid, with it only the owner |

```bash
python -m unittest
```
