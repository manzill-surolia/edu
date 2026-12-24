# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_explorer.py` | C4.3 | The loop goes on at `tool_use` and stops at `end_turn`; no word, no second search and no missing tool call ends it; every call gets a result; the conversation only grows; a cut-off, refused, empty or endless run is unfinished; the old loops show their bugs on the same replies |
| `test_normalizer.py` | C4.3 | A long file or search is cut and says so; every line can be reached by following the notes; one huge line is cut too |
| `test_tools.py` | C4.3 | Nothing outside `codebase/boxoffice/` is read; a wrong input is an error result; the prompt is the rule without its frontmatter; the six labelled steps are in the code |

```bash
python -m unittest
```

**Remember:** a loop is tested by what it does with a reply, so scripted replies are enough: no key, no cost, the same every time.
