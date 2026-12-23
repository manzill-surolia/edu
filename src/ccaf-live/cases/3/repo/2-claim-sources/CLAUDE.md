<!--
C3.2 · The project's memory for Claude Code: the contract for every hand-over
What it is for: Claude Code reads this file at the start of every session in this folder, and each subagent in
.claude/agents/ gets it too. That is how the format of a finding reaches them there.
What enforces the contract in the program: provenance/contract.py and provenance/report.py. In a Claude Code session
nothing does. Parts: how to run, the contract, the merge, researching in a session.
-->
# Research team: every claim keeps its source

Three subagents research a topic, a fourth merges their findings into a report.

- Run it with `python -m coordinator.pipeline` (scripted replies) and test it with `python -m unittest` before you finish a change.
- Never read or print `.env`. Every source in `backend/library.py` is invented.

## The contract for a hand-over

A research subagent hands over findings, never a summary: JSON with a list called `findings`. Each finding has this format:

@.claude/schemas/structured_finding.json

- The format is in that one file. The program, Claude and this memory all read it there. Don't copy its fields into a prompt.
- A finding without its source breaks the contract. Correct the subagent that wrote it, never the synthesis: it hasn't seen the source.

## The merge

- Merge findings by claim, with their ids. Don't write them again in other words.
- Findings that disagree stay under one claim, with the date and the kind of each source. The newer one doesn't replace the older one.
- Code writes the sources into the report. No prompt may ask Claude to type a url again.

## When you are asked to research a topic in a session here

(If you are one of the subagents, skip this part and do the task in your prompt.)

1. Take each subagent's prompt from `prompts/coordinator_subagent_context.md`. Fill in every word in braces. Send
   `web-search`, `clinical-research` and, if there are documents, `document-analysis`.
2. Give back any finding that breaks the contract. Then number all findings F1, F2 and so on.
3. Give `synthesis` all of them, whole. No code adds the sources there, so ask it for a written report with the full source
   under each claim.
