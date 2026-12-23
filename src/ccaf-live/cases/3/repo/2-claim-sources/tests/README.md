# tests · The rule this project holds

| Tests in `test_claim_sources.py` | Exam page | The rule they hold |
| --- | --- | --- |
| `ContractTest` (5) | C3.2 | Prose, a missing field, a wrong date, a reworded or cut-off excerpt: none of it is accepted as a finding |
| `HandOverTest` (7) | C3.2 | A broken finding goes back to its subagent, synthesis gets every field, and whatever is missing is named under the report |
| `ReportTest` (7) | C3.2 | No claim without a finding, no lost side of a conflict, and every source written out with its date |
| `BeforeAndAfterTest` (4) | C3.2 | The same five sources give 0 of 4 traced claims before and 3 of 3 after; the prompts are complete |

```bash
python -m unittest
```

**Remember:** the test that matters most compares the two reports. Both teams read the same sources; only one can say what it read.
