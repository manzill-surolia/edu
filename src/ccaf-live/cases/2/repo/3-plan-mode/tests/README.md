# tests · The rules this project holds

| File | The rules it holds |
| --- | --- |
| `test_choose.py` | The migration touches 47 files. An open question or many files need a plan, one clear change doesn't |
| `test_plan_check.py` | A forgotten file, a wrong order, a phase without its tests: each one is found. A plan in any shape is a finding, never a crash |
| `test_contract.py` | After phase 1 all 12 routes keep their promises. A guard that is commented out, or a route that `app.js` no longer uses, is found |
| `test_session.py` | Plan mode writes nothing, also not in the same message as the plan. A "done" from Claude doesn't end a phase |

```bash
python -m unittest
```

These are the Python tests. The shop's own tests lie beside its code in `src/` and run with `npm test`.

**Remember:** most of these tests try to get around a rule. A check that only sees good code proves little.
