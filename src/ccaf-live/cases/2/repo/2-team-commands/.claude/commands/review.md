---
# /review: the team's code review, the same prompt for everybody.
#   - Type /review src/api/loans.ts src/components/LoanForm.tsx,
#     or only /review for the change you are working on.
#   - Everybody who pulls has it, because this folder is in git.
#   - The file's name is the command's name.
#   - description shows in the / menu. Claude reads it too,
#     so it can start the review when you ask for one.
#   - disallowed-tools: the edit tools are blocked. Bash is not on the list.
#   - $ARGUMENTS below becomes all that you typed.
#   - A line with @ and a path adds that file to the prompt.
#   - Claude Code removes this part, comments too, before Claude gets it.
description: Review files, or the change you are working on, against the team's standards
argument-hint: "[files]"
disallowed-tools: Edit Write NotebookEdit
---
Review code for our team.
Files to review: $ARGUMENTS

If no file is named there, run `git status --short` and `git diff HEAD`, and review the files that changed.
Look at each file on its own. With more than one file, then check how they work together.

Our standards:
@.claude/rules/api-conventions.md
@.claude/rules/testing.md

Report only:

- bugs: a crash, a wrong result, or a failure that nobody handles
- security problems: input that isn't checked, or a secret in the code
- code that breaks one of the standards above

Leave out style, because the linter checks it. Leave out small speed gains and code that is only unusual.

Answer for each file:

### path/of/the/file
- HIGH, MEDIUM or LOW, line number: what goes wrong and when. Then how to fix it.
Good: one thing worth keeping.
Unclear: a question, if you have one.

A finding to report: "HIGH, line 12: `fetch()` in `save` has no catch. Without a network the page waits for ever.
Catch the error and show it."
A finding to leave out: "`count` could be const." The linter says so already.
