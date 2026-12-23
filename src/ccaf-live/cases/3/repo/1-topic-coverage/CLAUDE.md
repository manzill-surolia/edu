<!--
C3.1 · The project's memory for Claude Code: map first, then start the subagents
What it is for: Claude Code reads this file at the start of every session in this folder, so a change to the project keeps
the rule. It is guidance for the person or model who edits the files; it enforces nothing.
What enforces the rule at run time: coordinator/topic_map.py. Parts: how to run, the rule, where each thing goes.
-->
# Research team: cover the whole topic

A coordinator maps a topic, starts one search subagent per domain and writes a report that says what it covers.

- Run it with `python -m coordinator.research` (scripted replies) and test it with `python -m unittest` before you finish a change.
- **The rule:** no subagent starts before the map is accepted: a domain or a reason for every angle, and no subject in two
  domains. Then one subagent per domain. The checks are in `coordinator/topic_map.py`. Don't move them into a prompt.
- Don't put a fixed list of domains into the code or a prompt. The angles are questions; the domains come from the topic.
- A subagent is one file in `.claude/agents/`. The program and Claude Code read the same file. Add a new one to `tools` in
  `research-coordinator.md` too; a test compares them. The six subagents only search; `search-any-domain` has to stay.
- The coverage note is written by code, in `coordinator/coverage.py`. A gap must never look like a covered domain.
- Every source in `backend/library.py` is invented. Its labels must not reach Claude. Never read or print `.env`.

If you are the research coordinator or one of its search subagents, skip this file and do the task you were given.
