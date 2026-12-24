<!--
C6.1 · The project's memory for Claude Code: no claim is rejected for its format, and no date is guessed
What it is for: Claude Code reads this file at the start of every session in this folder, so a change to the schema
or the prompt keeps those two promises. The program never sends it to Claude: that prompt is prompts/flexible.md.
Parts: how to run, the two promises, where each thing goes. The details are in .claude/rules/extraction.md.
-->
# Insurance claims: one schema for three sources

Turns claim forms from three sources (`documents/`) into records with one date format.

- Run it with `python -m extraction.extract` (scripted replies) and test it with `python -m unittest` before you finish a change.
- **A valid claim is never rejected.** Only `claimId` needs a value. A gap is null and gets a route in `validation/routing.py`.
- **A date is never guessed.** `validation/dates.py` keeps a date only when the printed text has one reading and Claude
  gave the same date. Don't weaken that check because the prompt already asks for it. It can't tell which date on the
  form is the claim date, so after a prompt change compare with `documents/labels.json`: the program does it, with `--live`.
- The schema is in `schemas/claim_tool.py`, the date rules are in `prompts/flexible.md`. Change them together with
  `validation/dates.py`: a test compares the prompt's table with the code.
- `RIGID_TOOL` and `prompts/rigid.md` show the old state. Leave them as they are.
- Example dates in the prompt must not come from a form in `documents/`. Never change a form or a label to make a test pass.
- Never read or print `.env`.
