# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_audit.py` | C1.2 | The old descriptions fail the audit and the new ones pass; a lost boundary or a copied description is found |
| `test_order_lookup.py` | C1.2 | Only the words differ between the set-ups; the history returns 25 orders and no tracking number; a wrong or extra call isn't counted as right; no labelled request is in the prompt |

```bash
python -m unittest
```

**Remember:** the picks in these tests are scripted, so the tests hold the code, not Claude.
