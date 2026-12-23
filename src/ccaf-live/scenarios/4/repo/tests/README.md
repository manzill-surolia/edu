# tests · One file per exam page

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_fix_bug.py` | S4.1 | Edit refuses two matches and changes nothing; Read + Write works without a unique text |
| `test_explore.py` | S4.2 | One Grep misses three callers; a file too many counts as a mistake |
| `test_which_servers.py` | S4.3 | Local beats project beats user; the token itself is nowhere in `.mcp.json` |
| `test_tool_descriptions.py` | S4.4 | `find_callers` follows aliases and wrappers; the server uses the clear description |
| `test_legacy_session.py` | S4.5 | The notes survive a new session; changed files are named; no notes means a fresh start |
| `test_boilerplate.py` | S4.6 | An existing file is never written; a new one is checked |

```bash
python -m unittest
```

These are the tests of this project. `legacy/depot/tests.py` belongs to the old code: there one test fails on purpose.
