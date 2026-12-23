# runner · Starts `claude`, or plays back a saved reply

| File | Exam page | What it does |
| --- | --- | --- |
| `claude_cli.py` | S5.1 | `run()` starts the command and returns its JSON. Also loads prompts and schemas, and says where `REVIEW.md` is |

```
python -m review.headless          run() reads replays/headless/review.json
python -m review.headless --live   run() starts `claude -p ...` and reads what it prints
```

**Remember:** a failed run exits with an error code but still prints its JSON. Read it to learn why.
