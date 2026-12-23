<!--
C3.3 · The project's memory for Claude Code: the contract for errors
What it is for: Claude Code reads this file at the start of every session in this folder, and each subagent in
.claude/agents/ gets it too. That is how the format of an error reaches them there.
What enforces the contract in the program: subagents/search.py, subagents/runner.py and coordinator/recovery.py. In a
Claude Code session nothing does. Parts: how to run, the contract, the recovery, the report, research in a session.
-->
# Research team: a failure is never an empty result

A coordinator starts subagents that read documents, decides what to do after an error, and the report names every gap.

- Run it with `python -m coordinator.research` (scripted replies) and test it with `python -m unittest` before you finish a change.
- Never read or print `.env`. Every document in `backend/sources.py` is invented.

## The contract for an error

A search that failed gives an error with these fields:

@.claude/schemas/structured_error.json

- A search that worked and found nothing is no error: `isError` is false and the list is empty.
- An error that comes back as an empty list, or as a bare "unavailable", breaks the contract. Correct it where the failure
  happens. No later step can find the reason again.
- The format is in that one file. A new `error_type` goes there, into `KINDS` in `subagents/search.py` if a source can cause
  it, and into `TO_DO` in `coordinator/gaps.py`.

## After an error

- The coordinator decides. The limits are in `no_use()` in `coordinator/recovery.py`. Don't move them into a prompt.
- `is_retryable` false means: don't ask this source again for this section.

## The report

- Code writes the notes under each section, from the recorded searches. No prompt may ask Claude to leave a gap out.
- "Nothing published" and "not reached" are two different things. Say which source answered.

## When you are asked to research a question in a session here

(If you are one of the subagents, skip this part and do the task in your prompt.)

Start `document-analysis` once for each section. After an error search for less, or in another source, at most twice for a
section. Then give `synthesis` every finding and every error, whole. No code writes the notes there, so ask for them.
