<!--
Domain 5 · The project's memory for Claude Code: the long cases of Reedmoor Bank
What it is for: Claude Code reads this file at the start of every session in this folder, so a change follows the
project's own rules. It is guidance for whoever edits the code; it enforces nothing at run time.
Parts: how to run and test, the rules that hold in every program, where a new part goes.
-->
# Reedmoor Bank: work that stays reliable when it gets long

A made-up small bank whose assistant answers customers, looks into complaints and reads documents. One program per folder.

- Run a program with `python -m folder.module`, for example `python -m context.long_case`. Without `--live` it uses
  scripted replies. Run `python -m unittest` before you finish a change.
- **One agent loop:** `run_agent()` in `agent/loop.py`. One question without tools: `ask()` or `ask_in_shape()` in
  `agent/answers.py`. Import them, don't write others.
- **A conversation only grows.** Never change the system prompt, the tools or an earlier message between two requests. What is
  new goes to the end. To get rid of an old history, start a new conversation from the facts.
- **Code copies exact values, Claude never does.** Amounts and days go from a tool's result into `CaseFacts`
  (`context/case_facts.py`). Code also does the sums.
- Cut a look-up before it is sent the first time: `NEEDED` in `context/case_facts.py` has the fields.
- **The support desk never guesses a customer** (`escalation/`). `identify()` makes it certain, from what the customer wrote. No tool
  takes a customer number, and search results give Claude a count, not records. An action needs its rule in `backend/rules.py`.
- **A person gets a case for one of the three `REASONS`** in `tools/desk_tools.py`, each with a proof in `proof()`. Never add a mood
  or a confidence score.
- **No answer is not the same as "nothing found".** `ask_in_shape()` returns `None` when nothing usable came back. Say what is
  missing; never leave it out.
- **Every error of a source gets the one form** in `errors/error_form.py`. A new source needs a reader in `READERS`, a new category a line
  in `CATEGORIES`. Never pass an empty list on for an error. `Area` in `errors/coverage.py` decides what is a gap, not Claude.
- **A finding about code needs a line of the file as proof**, and it is saved the moment it is made (`exploration/`). `Manifest` writes both
  files; never write into them another way. An explorer only looks: give it no tool that changes code. `backend/core2/` has its three
  mistakes on purpose; don't repair them.
- **Nobody types a confidence threshold in** (`review/`). `Labels` works them out, for each field on each kind of form. No threshold means that a
  person checks. Never lower one to make the queue fit: what has no room waits. Only a sample, or a field of which people check every
  value, gives labels.
- **A figure never travels without its source** (`provenance/`). `Finding` holds claim, quote, source and dates, and code fills in the source. Dates are
  fields of their own, in ISO form. `part_of()` decides what is contested, not Claude: no average, no winner, and a repeated figure is no second source.
- A tool returns `{"content": [...], "isError": bool}` and never crashes. The bank's "no" is a `BankError` with its reason.
- Files called `old_*.py` are wrong on purpose; never use or repair them.
- Sizes in a run are counted from what was really sent. Scripted replies say nothing about how well Claude does.
- A new program gets its own folder, a scripted Claude in `demo/`, a test file, and its data in `backend/`.
- Never read or print `.env`.
