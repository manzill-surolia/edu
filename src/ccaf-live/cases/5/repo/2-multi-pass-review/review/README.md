# review · The passes and the merge

| File | Exam page | What it does |
| --- | --- | --- |
| `multi_pass.py` | C5.2 | The program: the old single pass, pass 1 (one request per file), pass 2 (all files, one question) |
| `prompts.py` | C5.2 | The three prompts. Each new one says what the other pass takes care of |
| `command.py` | C5.2 | Builds the `claude -p` command, starts it, and checks that the run finished |
| `merge.py` | C5.2 | One list from both passes: tagged, without repeats; finds one line with two verdicts; writes the comment |
| `diff.py` | | Cuts the diff into one piece per file and puts a number before every line |

```
pr.diff --> diff.py --> one file   --> pass 1 --+
                    --> one file   --> pass 1 --+--> merge.py --> one comment
                    --> ...                     |
                    --> all files  --> pass 2 --+
```

| | Pass 1 | Pass 2 |
| --- | --- | --- |
| A request holds | One changed file | All changed files |
| How many requests | One per file | One |
| It is asked for | What this file alone shows | What needs two files to see |
| Schema | `local-review.json`: one place per issue | `integration-review.json`: two places per issue, `from` and `to` |
| It can't find | A caller that still expects the old result | (it is told to leave out what one file shows) |

The schemas are in `.claude/schemas/`. JSON can't hold comments, so here is why they look as they do: `from` and `to` are
both required, so an issue of pass 2 can't be written down without a second place. `severity` is short and stands last,
because the docs warn that a list can end too early when its entries end with a long text.

**Remember:** a pass can only find what its request holds. Decide first which files belong together, then write the prompt.
