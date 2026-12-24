---
# D3.2 · /summarize-pr: what a pull request changes, how risky it is, which test is missing
# A team command. It is in git, so everybody who clones the repository can type /summarize-pr.
# Type it on your branch before you open the pull request. A new file counts after `git add`.
# Words after the name go to the end of the text: /summarize-pr it goes live on Friday.
# The !`...` line runs git diff before Claude reads this text, and the output takes its place.
# The example at the end shows the form of the answer better than a description does.
# allowed-tools: this git diff would need your permission, and a ! line can't ask for it.
# Without the entry the whole command stops. Only in auto mode Claude gets to run the line itself.
# The entry names one exact command, not every git diff.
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
