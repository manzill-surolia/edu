<!--
The project's memory for Claude Code: measure each claim type on its
own before anything is automatic.
  - Loaded by: Claude Code, at the start of every session in this
    folder, so a change to the prompt or the routing keeps the
    measuring honest.
  - The program never sends it to Claude: that prompt is in
    extraction/prompt.py.
  - Parts: how to run, the rules of measuring, where each thing goes.
  - More on vehicle claims: .claude/rules/vehicle-claims.md.
-->
# Insurance claims: measured per claim type

Extracts insurance claims and decides which of them need no person. Three types: medical, property, vehicle.

- Run it with `python -m calibration.report` (scripted replies) and test it with `python -m unittest` before you finish a change.
- **No claim type is automatic without labelled claims of its own.** No threshold means that a person checks every claim.
- **A labelled claim is never an example in the prompt.** Claude would have seen the answer, and the accuracy would mean nothing.
- The sample is taken type by type (`calibration/sample.py`). A new claim type gets a size in `SIZES` and its fields in
  `FIELDS` in `extraction/schema.py`. Until then it is sampled, but never automatic.
- Every doubt leads to a person: `route()` in `review/routing.py` returns "automatic" last. Add a new doubt above that line, with
  a test.
- Never change `claims/labelled.jsonl` or `claims/vehicle_texts.txt` to make a number better. People wrote those answers.
- The replies in `demo/` are written by hand. Never quote their accuracy as a result; use `--live`.
- Never read or print `.env`.
