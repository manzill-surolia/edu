# ci · What the review job does

| File | Exam page | What it does |
| --- | --- | --- |
| `review_pr.py` | C2.5 | The program: the old job, then the whole new job on your computer, with a pretend GitHub |
| `claude_cli.py` | C2.5 | The `claude -p` command, and the one place that starts it. Without `--live` it returns a scripted result |
| `read_result.py` | C2.5 | The review out of what `claude` printed, or the reason why there is none |
| `diff_lines.py` | C2.5 | Numbers the lines of the diff for Claude, and lists the lines that can take a comment |
| `post_comments.py` | C2.5 | One comment per issue, on its line, and a summary. The workflow runs it as its last step |
| `github_api.py` | C2.5 | The three GitHub calls, and `PretendGitHub`, which sends nothing |

`.github/workflows/pr-review.yml` uses two of them from the command line:

```
git diff ... > pr.diff
python3 -m ci.diff_lines pr.diff > numbered.diff
claude -p ... < numbered.diff > review-findings.json
python3 -m ci.post_comments review-findings.json pr.diff
```

| In the JSON that `claude` prints | What it tells you |
| --- | --- |
| `subtype` | `success`, or the limit that stopped the run |
| `is_error` | `true` after an API or sign-in error. `subtype` still says `success` then |
| `structured_output` | The review, checked against the schema. Missing when there is none |
| `result` | Claude's answer as text. It can look like JSON, but only `structured_output` is checked against the schema |

**Remember:** read `subtype` and `is_error` first, then `structured_output`. A missing review is not a clean one.
