# tests · The rules this project holds

| File | Exam page | The rules it holds |
| --- | --- | --- |
| `test_read_result.py` | C2.5 | A stopped run, an error, JSON in the text and data that breaks the schema are not reviews. A review without issues is one |
| `test_diff_lines.py` | C2.5 | Each number is the line in the new file, also when a removed line looks like a file name |
| `test_post_comments.py` | C2.5 | Every issue lands on its line or in the summary. The next push repeats nothing. A person's comment hides nothing |
| `test_workflow.py` | C2.5 | The workflow runs the same command as the program. `.claude/CLAUDE.md` explains every level of the schema. A failed run posts nothing |
| `helpers.py` | | A review and the result of a run, with the values a test names |

```bash
python -m unittest
```

**Remember:** `test_without_the_check_the_loop_stops_before_the_last_issue` posts without looking at the diff. One line outside it, and the issue after it is never posted.
