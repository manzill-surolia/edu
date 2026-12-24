# demo · A stand-in for the claude command, so the project runs without a key

| File | Used by |
| --- | --- |
| `stand_in.py` | `evals/compare.py` without `--live`, and the tests |

It gets the same command and the same diff as Claude Code would, and prints the same kind of JSON. Inside is a list of ten
remarks, each with a pattern to look for in the diff:

| Remarks | When they are left out |
| --- | --- |
| 4 real bugs | Never |
| 5 that people dismissed before | When the standards that were sent have the rule with that name, for example `express_middleware` |
| 1 that is new, the `ORDER BY` text | When you write the rule `sql_from_a_fixed_list` |

So you can try it: delete a rule from `.claude/CLAUDE.md`, run `python -m evals.compare`, and its remark is back.

**Remember:** scripted replies prove what the code sends and counts. They say nothing about how well Claude reviews.
