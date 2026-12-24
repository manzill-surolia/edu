# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_which_rules.py` | C4.2 | Every test file gets one rule, the one of its area; before, each got all three sets; the move lost no line; `/generate-test` brings the rule in before the tests are written; the check finds a gap, an overlap, a typing mistake and a test in the wrong style |
| `test_rule_loader.py` | C4.2 | The signs in a pattern, the three ways to write `paths`, a field called `globs`, when a rule arrives, and paths that are no file of this project |

```bash
python -m unittest
```

These are the tests of the Claude Code set-up. The tests in `src/` belong to the sample app and don't run here.

The first test is the one to copy into your own project. It fails as soon as somebody adds a test file that no rule knows.

**Remember:** test the rules like code. They break when a folder gets a new name.
