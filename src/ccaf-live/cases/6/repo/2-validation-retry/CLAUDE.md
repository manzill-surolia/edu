<!--
C6.2 · The project's memory for Claude Code: when an extraction is retried, and when a person gets it
What it is for: Claude Code reads this file at the start of every session in this folder, so a change to the checks or
the prompts keeps these rules. The program never sends it to Claude; in the program the rules are validation/decide.py.
Parts: how to run, retry or escalate, the error feedback template, where each thing goes.
-->
# Financial reports: check, retry, or a person

Reads three figures out of financial reports (`reports/`) and checks them before anything is saved.

- Run it with `python -m extraction.pipeline` (scripted replies) and test it with `python -m unittest` before you finish a change.

## Retry with error feedback

Claude can find the answer in the report, so tell it what is wrong and let it read again. At most two retries.

- Text for a number, or a missing field.
- A figure that is not on the report's line for it.
- Revenue minus expenses is not the net income.
- null, although the report has a line with an amount.

## Escalate to a person

- The report doesn't give the figure. Never retry this one.
- The same figures come back after a retry. The report may contradict itself.
- Two retries are used up.
- The checks pass, but Claude says `low` confidence or names a problem in `flags`. (When a check
  failed that a retry can fix, the retry comes first.)

## Error feedback template

What is wrong, with the figures and their names. The lines of the report around it. The request to correct the whole
record. Never "invalid, try again", and never a request to make the sum work. `feedback()` in `extraction/prompts.py`
fills it.

## Where things go

- A new check goes into `check()` in `validation/figures.py`, with a test. First decide which list it belongs to:
  `fixable` or `absent`.
- Code never writes a figure into a record. It reports what is wrong; the figure comes from the report or from a person.
- During a conversation `system`, `tools` and earlier messages stay as they are. New text goes at the end.
- Never change a report or a label to make a test pass. Never read or print `.env`.
