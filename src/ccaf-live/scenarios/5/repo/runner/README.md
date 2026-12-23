# runner · Starts `claude`, or plays back a saved reply

| File | Exam page | What it does |
| --- | --- | --- |
| `claude_cli.py` | S5.1 | `run()` starts the command and returns its JSON. Also loads prompts, schemas and `REVIEW.md`, the text files without their notes for people |

```
python -m review.headless          run() reads replays/headless/review.json
python -m review.headless --live   run() starts `claude -p ...` and reads what it prints
python -m runner.claude_cli prompts/review_diff.md   the prompt as Claude gets it: the workflow sends this
```

**Remember:** a failed run exits with an error code but still prints its JSON. Read it to learn why.
