# demo · The work the program plays through

| File | Used by |
| --- | --- |
| `work.py` | `checks/which_rules.py` and the tests |

It holds only paths: the test file that shows the problem, a session that crosses two areas, a test that doesn't exist
yet, two tests that somebody may add later, and one test per area to measure.

There are no scripted Claude replies here, because the program never calls Claude. It works out what Claude would have
in its context, not what Claude would write.

**Remember:** what loads can be worked out from the files. How well Claude follows it can't.
