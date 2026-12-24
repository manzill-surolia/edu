---
# /summarize-pr: what a pull request changes, its risk, the missing test.
#   - A project-scoped slash command in .claude/commands/: team-wide
#     availability via version control. Whoever clones can type it.
#   - Type it on your branch before you open the pull request.
#     A new file counts after `git add`.
#   - Words after the name go to the end:
#     /summarize-pr it goes live on Friday.
#   - The !`...` line runs git diff first; its output takes its place.
#   - The example at the end shows the answer's form best.
#   - allowed-tools: the git diff would need your permission, and a !
#     line can't ask. Without the entry the whole command stops.
#     Only in auto mode does Claude get to run the line itself.
#   - The entry names one exact command, not every git diff.
description: Summarize a branch for its pull request as JSON. What changed, the risk, the missing test.
allowed-tools: Bash(git diff --merge-base main)
---

Summarize this change for the people who review it.

What is different from `main`:

!`git diff --merge-base main`

If nothing is different, say so in one sentence. Otherwise answer with one JSON object and nothing else:

- `files_changed`: every changed file
- `change_categories`: one or more of `bug_fix`, `feature`, `refactor`, `test`, `docs`
- `risk_level`: `low`, `medium` or `high`. A change to payments, orders or a migration is `high`.
- `why`: the reason for the risk level, in one sentence
- `missing_test`: the case that no test covers, or `null`

Example. The change checks the postcode in `src/checkout/AddressForm.tsx` and has no test. The answer:

{"files_changed": ["src/checkout/AddressForm.tsx"], "change_categories": ["feature"], "risk_level": "medium", "why": "A check that is too strict stops a customer from paying.", "missing_test": "a postcode with a space at the end"}
