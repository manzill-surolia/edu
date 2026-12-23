<!--
C3.4 · The project's memory for Claude Code: summaries in the context, full findings in files
What it is for: Claude Code reads this file at the start of every session in this folder, and each subagent in
.claude/agents/ gets it too. That is how the format of a summary reaches them there.
What enforces it in the program: session/compact.py (size and counts) and session/manifest.py (no search twice). In a
Claude Code session nothing does. Parts: how to run, the two outputs, the manifest, research in a session.
-->
# Research team: the coordinator reads summaries

A coordinator works for hours with a team of subagents. Its context holds summaries. The findings are in files.

- Run it with `python -m coordinator.research` (scripted replies) and test it with `python -m unittest` before you finish a change.
- Never read or print `.env`. Every source in `backend/library.py` is invented.

## Two outputs of every research subagent

1. **A file with the full findings:** `projects/<session>/<subagent>-<n>_findings_full.json`. A list. Each finding has `id`,
   `claim`, `source_url`, `title`, `source_type`, `publication_date` and `domain`.
2. **A summary for the coordinator,** at most 500 tokens, in this format:

@.claude/schemas/subagent_output_compact.json

- No page text, no reasoning and no list of all findings in a summary. A new field there costs context in every later request.
- "Searched, and nothing there" is `domains_uncovered`. "Not searched" or "cut off" is `domains_unfinished`. Keep them apart.

## The manifest

- `projects/<session>/subagent_findings_manifest.json` says who covered what, and what is open. Trust it, not your memory.
- Only `session/manifest.py` writes it in the program. The rule against a second search is `refusal()` there. Don't move it
  into a prompt.
- Only synthesis opens the files with full findings. Don't give the coordinator a tool for that.

## When you are asked to research a topic in a session here

(If you are one of the subagents, skip this part and do the task in your prompt.)

1. Read the manifest of the session, if there is one. If not, choose the domains and start one.
2. Start `web-search` and `document-analysis` for 1 to 3 open domains each. Name the session folder in the prompt.
3. After each summary, update the manifest. Then decide what is next.
4. At the end give `synthesis` the summaries and the names of the files.
